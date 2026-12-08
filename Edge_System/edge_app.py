"""위험 구역 침입 감지 Edge 프로그램 (PySide6 GUI): F1 위험 구역 진입, F2 카메라 이동 감지

실행: python edge_app.py
  1. 로그인 화면에서 서버 주소, 아이디, 비밀번호 입력 (토큰은 메모리에만 두고 종료하면 버림)
  2. [감지 시작]: 웹캠 실시간 화면에서 YOLOv5 로 사람을 검출하고
     - 새 객체가 나타나면 게시 (기존 change detection, ChangeDetection.add)
     - 발 위치가 위험 구역 안에 들어오면 '위험 구역 진입' 게시 (ChangeDetection.check_zone)
     - 카메라가 기준 화면에서 움직이면 '카메라 이동' 게시, 구역 판정 중지 (ChangeDetection.check_camera)
  3. [구역 편집] (관리자 계정만): 실시간 화면 위에서 꼭짓점 4개를 끌어 맞춘 뒤 [저장]
     저장하면 그때 화면이 카메라 이동 감지의 새 기준 화면이 된다
"""
import sys
import time
from pathlib import Path

import cv2
import requests
from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from changedetection import DEFAULT_HOST, ChangeDetection, login  # noqa: E402

WEIGHTS = ROOT / 'yolov5s.pt'
SAVE_DIR = ROOT / 'runs' / 'edge_app'  # 게시한 이미지를 로컬에도 저장하는 위치
CONF_THRES, IOU_THRES = 0.25, 0.45     # detect.py 기본값과 같음
WARMUP_SECONDS = 1.5  # 웹캠은 켜진 직후 자동 노출이 맞춰질 때까지 어두운 프레임이 나오므로 이 시간 동안은 버린다


class DetectWorker(QThread):
    """카메라 프레임을 읽어 YOLOv5 검출 → ChangeDetection(게시, 위험 구역 판정) → 화면으로 프레임 전달"""
    frame_ready = Signal(QImage)
    log = Signal(str)
    stopped = Signal(str)  # 끝난 이유 (정상 정지면 빈 문자열)

    def __init__(self, source, session):
        super().__init__()
        self.source = int(source) if source.isdigit() else source
        self.session = session
        self.running = True
        self.cd = None  # 화면에서 구역 편집할 때 사용 (모델과 함께 스레드 안에서 만들어짐)

    def run(self):
        self.log.emit('YOLOv5 모델을 불러오는 중...')
        try:
            # torch·YOLOv5 는 불러오는 데 10초 가까이 걸려서, 로그인 창이 바로 뜨도록 감지를 시작할 때 불러온다
            import torch
            from models.common import DetectMultiBackend
            from utils.augmentations import letterbox
            from utils.general import check_img_size, non_max_suppression, scale_boxes
            from utils.plots import Annotator, colors
            from utils.torch_utils import select_device

            device = select_device('')
            model = DetectMultiBackend(WEIGHTS, device=device)
            stride, names, pt = model.stride, model.names, model.pt
            imgsz = check_img_size(640, s=stride)
            self.cd = ChangeDetection(names, self.session, log=self.log.emit)
        except Exception as e:  # 모델 파일 없음 등: 스레드가 조용히 죽지 않도록 화면에 알림
            self.stopped.emit(f'감지를 시작할 수 없습니다: {e}')
            return

        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            self.stopped.emit(f'카메라(소스 {self.source})를 열 수 없습니다.')
            return
        if isinstance(self.source, int):  # 웹캠만 (영상 파일은 처음부터 밝기가 정상)
            started = time.monotonic()
            while self.running and time.monotonic() - started < WARMUP_SECONDS:
                cap.read()
        self.log.emit(f'감지 시작 (소스 {self.source})')

        reason = ''
        while self.running:
            ok, im0 = cap.read()
            if not ok:
                reason = '카메라에서 영상을 받을 수 없습니다.'
                break

            self.cd.check_camera(SAVE_DIR, im0)  # F2: 카메라 이동 감지 (박스를 그리기 전 원본으로 비교)

            # 전처리 → 검출 (detect.py 와 같은 순서)
            im = letterbox(im0, imgsz, stride=stride, auto=pt)[0]
            im = torch.from_numpy(im.transpose((2, 0, 1))[::-1].copy()).to(model.device).float()[None] / 255
            det = non_max_suppression(model(im), CONF_THRES, IOU_THRES)[0]

            annotator = Annotator(im0, line_width=2, example=str(names))
            detected = [0 for _ in range(len(names))]
            persons = []  # F1: 위험 구역 판정용 사람 박스
            if len(det):
                det[:, :4] = scale_boxes(im.shape[2:], det[:, :4], im0.shape).round()
                for *xyxy, conf, cls in reversed(det):
                    c = int(cls)
                    detected[c] = 1
                    if names[c] == 'person':
                        persons.append([float(v) for v in xyxy])
                    annotator.box_label(xyxy, f'{names[c]} {conf:.2f}', color=colors(c, True))
            im0 = annotator.result()

            self.cd.check_zone(persons, SAVE_DIR, im0)  # F1: 위험 구역 진입 판정 (구역을 im0 에 그림)
            self.cd.add(names, detected, SAVE_DIR, im0)  # 기존 change detection

            rgb = cv2.cvtColor(im0, cv2.COLOR_BGR2RGB)
            h, w = rgb.shape[:2]
            self.frame_ready.emit(QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy())

        cap.release()
        self.stopped.emit(reason)


class VideoView(QWidget):
    """실시간 화면. 편집 중이면 꼭짓점 4개를 그리고 마우스로 끌 수 있다 (좌표는 화면 크기에 대한 비율 0~1)."""
    HANDLE = 10  # 꼭짓점을 잡을 수 있는 거리(px)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(640, 480)
        self.image = None
        self.edit_points = None  # None 이면 편집 중 아님
        self.dragging = -1

    def set_image(self, image):
        self.image = image
        self.update()

    def image_rect(self):
        """영상이 비율을 유지한 채 그려지는 영역"""
        if self.image is None:
            return QRectF(self.rect())
        scale = min(self.width() / self.image.width(), self.height() / self.image.height())
        w, h = self.image.width() * scale, self.image.height() * scale
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def to_widget(self, p):
        r = self.image_rect()
        return QPointF(r.x() + p[0] * r.width(), r.y() + p[1] * r.height())

    def to_ratio(self, pos):
        r = self.image_rect()
        return [min(max((pos.x() - r.x()) / r.width(), 0.0), 1.0),
                min(max((pos.y() - r.y()) / r.height(), 0.0), 1.0)]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.black)
        if self.image is None:
            painter.setPen(Qt.white)
            painter.drawText(self.rect(), Qt.AlignCenter, '[감지 시작]을 누르면 실시간 화면이 나옵니다')
            return
        painter.drawImage(self.image_rect(), self.image)
        if self.edit_points is None:
            return
        twisted = ChangeDetection.is_twisted(self.edit_points)
        color = QColor(255, 165, 0) if twisted else QColor(255, 0, 255)  # 변이 교차하면 주황
        points = [self.to_widget(p) for p in self.edit_points]
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(color, 2))
        painter.setBrush(QColor(color.red(), color.green(), color.blue(), 50))
        painter.drawPolygon(QPolygonF(points))
        painter.setBrush(color)
        for i, p in enumerate(points):
            painter.drawEllipse(p, 7, 7)
            painter.drawText(p + QPointF(10, -10), str(i + 1))

    def mousePressEvent(self, event):
        if self.edit_points is None:
            return
        pos = event.position()
        dists = [(self.to_widget(p) - pos).manhattanLength() for p in self.edit_points]
        nearest = dists.index(min(dists))
        self.dragging = nearest if dists[nearest] <= self.HANDLE * 2 else -1

    def mouseMoveEvent(self, event):
        if self.edit_points is not None and self.dragging >= 0:
            self.edit_points[self.dragging] = self.to_ratio(event.position())
            self.update()

    def mouseReleaseEvent(self, event):
        self.dragging = -1


class LoginDialog(QDialog):
    """서버 로그인. 성공하면 self.session 에 login() 결과를 담는다."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Edge 로그인')
        self.session = None
        self.host = QLineEdit(DEFAULT_HOST)
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.message = QLabel()
        self.message.setStyleSheet('color: red')
        button = QPushButton('로그인')
        button.setDefault(True)
        button.clicked.connect(self.try_login)

        form = QFormLayout(self)
        form.addRow('서버', self.host)
        form.addRow('아이디', self.username)
        form.addRow('비밀번호', self.password)
        form.addRow(self.message)
        form.addRow(button)

    def try_login(self):
        try:
            self.session = login(self.host.text().strip(), self.username.text().strip(), self.password.text())
        except requests.HTTPError:
            self.message.setText('아이디 또는 비밀번호가 틀렸습니다.')
            return
        except requests.RequestException:
            self.message.setText('서버에 연결할 수 없습니다. 주소를 확인하세요.')
            return
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.worker = None
        self.setWindowTitle('위험 구역 침입 감지 - Edge')

        self.view = VideoView()
        role = '관리자' if session['is_staff'] else '일반 계정'
        self.user_label = QLabel(f"{session['username']} ({role})\n{session['host']}")
        self.source = QLineEdit('0')
        self.start_button = QPushButton('감지 시작')
        self.start_button.clicked.connect(self.toggle_detection)
        self.logout_button = QPushButton('로그아웃')
        self.logout_button.clicked.connect(self.logout)

        # F1 위험 구역 편집 (관리자만)
        self.zone_label = QLabel('감지를 시작하면 편집할 수 있습니다.')
        self.zone_label.setWordWrap(True)
        self.edit_button = QPushButton('구역 편집')
        self.reset_button = QPushButton('기본 사각형')
        self.save_button = QPushButton('저장')
        self.cancel_button = QPushButton('취소')
        self.edit_button.clicked.connect(self.start_edit)
        self.reset_button.clicked.connect(self.reset_edit)
        self.save_button.clicked.connect(self.save_edit)
        self.cancel_button.clicked.connect(self.end_edit)
        if not session['is_staff']:
            self.zone_label.setText('관리자 계정만 위험 구역을 바꿀 수 있습니다.')

        zone_box = QGroupBox('위험 구역')
        zone_layout = QVBoxLayout(zone_box)
        zone_layout.addWidget(self.zone_label)
        for button in (self.edit_button, self.reset_button, self.save_button, self.cancel_button):
            zone_layout.addWidget(button)

        side = QVBoxLayout()
        side.addWidget(self.user_label)
        side.addWidget(QLabel('카메라 소스 (웹캠 번호 또는 영상 경로)'))
        side.addWidget(self.source)
        side.addWidget(self.start_button)
        side.addWidget(zone_box)
        side.addStretch()
        side.addWidget(self.logout_button)

        top = QHBoxLayout()
        top.addWidget(self.view, 1)
        top.addLayout(side)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(140)
        root = QVBoxLayout()
        root.addLayout(top)
        root.addWidget(self.log_view)
        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)
        self.update_buttons()

    def add_log(self, message):
        self.log_view.appendPlainText(message)

    def update_buttons(self):
        running = self.worker is not None
        editing = self.view.edit_points is not None
        self.start_button.setText('감지 정지' if running else '감지 시작')
        self.source.setEnabled(not running)
        self.edit_button.setEnabled(self.session['is_staff'] and running and not editing)
        for button in (self.reset_button, self.save_button, self.cancel_button):
            button.setEnabled(editing)

    # ---------- 감지 시작/정지 ----------

    def toggle_detection(self):
        if self.worker is None:
            self.worker = DetectWorker(self.source.text().strip(), self.session)
            self.worker.frame_ready.connect(self.view.set_image)
            self.worker.log.connect(self.add_log)
            self.worker.stopped.connect(self.on_stopped)
            self.worker.start()
            if self.session['is_staff']:
                self.zone_label.setText('[구역 편집]으로 위험 구역을 지정하세요.')
        else:
            self.worker.running = False
        self.update_buttons()

    def on_stopped(self, reason):
        self.worker.wait()
        self.worker = None
        self.view.edit_points = None
        self.add_log('감지 정지' + (f': {reason}' if reason else ''))
        if reason:
            QMessageBox.warning(self, '감지 정지', reason)
        self.update_buttons()

    # ---------- F1 위험 구역 편집 ----------

    def start_edit(self):
        cd = self.worker.cd
        if cd is None:
            return  # 모델을 불러오는 중
        cd.paused = True  # 편집하는 동안 진입 판정을 멈춤
        self.view.edit_points = [p[:] for p in (cd.zone if len(cd.zone) == 4 else ChangeDetection.DEFAULT_QUAD)]
        self.zone_label.setText('꼭짓점 4개를 끌어 바닥의 위험 구역에 맞춘 뒤 [저장]을 누르세요.')
        self.view.update()
        self.update_buttons()

    def reset_edit(self):
        self.view.edit_points = [p[:] for p in ChangeDetection.DEFAULT_QUAD]
        self.view.update()

    def save_edit(self):
        points = self.view.edit_points
        if ChangeDetection.is_twisted(points):
            QMessageBox.warning(self, '저장할 수 없음', '변이 서로 교차합니다. 꼭짓점을 순서대로 둘러가게 옮기세요.')
            return
        error = self.worker.cd.save_zone(points)
        if error:
            QMessageBox.warning(self, '저장 실패', error)
            return
        self.end_edit()
        self.zone_label.setText('저장했습니다. 감시를 다시 시작합니다.')

    def end_edit(self):
        if self.worker is not None and self.worker.cd is not None:
            self.worker.cd.paused = False
        self.view.edit_points = None
        self.view.update()
        self.update_buttons()

    # ---------- 로그아웃 / 종료 ----------

    def stop_worker(self):
        if self.worker is not None:
            self.worker.running = False
            self.worker.wait()

    def logout(self):
        self.stop_worker()
        self.session = None  # 토큰을 버림
        self.close()
        show_login()

    def closeEvent(self, event):
        self.stop_worker()
        event.accept()


def show_login():
    dialog = LoginDialog()
    if dialog.exec() == QDialog.Accepted:
        window = MainWindow(dialog.session)
        window.show()
        app.main_window = window  # 창이 사라지지 않도록 참조 유지


if __name__ == '__main__':
    app = QApplication(sys.argv)
    show_login()
    sys.exit(app.exec() if getattr(app, 'main_window', None) else 0)
