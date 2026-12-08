import os
import cv2
import time
import pathlib
import getpass
import requests
import numpy as np
from datetime import datetime
from dotenv import load_dotenv

# 이 파일 옆의 .env 를 읽어 환경변수로 등록한다 (.env 는 git 에 올리지 않음, 형식은 .env.example 참고)
load_dotenv(pathlib.Path(__file__).resolve().parent / '.env')

# 서버 주소 기본값 (비밀값이 아니므로 .env 에서 바꿀 수 있게만 함). 계정은 실행할 때 로그인해서 받는다.
DEFAULT_HOST = (os.environ.get('SERVICE_HOST') or 'https://eunseokchoi.pythonanywhere.com').rstrip('/')
REQUEST_TIMEOUT = 5  # 서버 요청 제한 시간(초)
LOGIN_TIMEOUT = 30  # 로그인은 서버의 비밀번호 검사가 느려(PythonAnywhere 에서 5~12초) 따로 길게 둔다


def login(host, username, password):
    """서버에 로그인해 토큰을 받는다. 비밀번호는 저장하지 않고 토큰도 메모리에만 둔다.

    반환: {'host', 'token', 'user_id', 'username', 'is_staff'}
    실패하면 requests.RequestException (연결 실패, 아이디/비밀번호 오류 400) 을 그대로 올린다.
    """
    host = host.rstrip('/')
    res = requests.post(host + '/api-token-auth/', {'username': username, 'password': password},
                        timeout=LOGIN_TIMEOUT)
    res.raise_for_status()
    body = res.json()
    return {'host': host, 'token': body['token'], 'user_id': body['user_id'],
            'username': body.get('username', username), 'is_staff': body.get('is_staff', False)}


def login_from_terminal():
    """detect.py 처럼 GUI 없이 실행할 때 터미널에서 아이디/비밀번호를 입력받아 로그인한다."""
    username = input(f'[{DEFAULT_HOST}] 아이디: ')
    return login(DEFAULT_HOST, username, getpass.getpass('비밀번호: '))


class ChangeDetection:
    result_prev = []
    POST_TAG = os.environ.get('POST_TAG', '')  # 게시물 제목 앞에 붙일 식별 문자열 (예: 학번 뒤 4자리)
    token = 'token'
    title = ''
    text = ''

    # --- F1 위험 구역 진입 판정 설정 ---
    INTRUSION_MIN_SECONDS = 0.3  # 발 위치가 몇 초 동안 계속 구역 안이어야 진입으로 판단할지 (순간 오검출 무시)
    ZONE_EXIT_SECONDS = 1.5      # 몇 초 동안 계속 구역 밖이어야 진입 상태를 풀지 (검출이 잠깐 끊겨도 중복 게시 방지)
    DEFAULT_QUAD = [[0.3, 0.55], [0.7, 0.55], [0.85, 0.95], [0.15, 0.95]]  # 처음 지정할 때 보여줄 사각형

    # --- F2 카메라 이동 감지 설정 ---
    MOVE_SHIFT = 0.05        # 화면 모서리가 화면 폭의 5% 이상 어긋나면 이동으로 본다
    MOVE_MIN_MATCHES = 15    # 기준 화면과 맞는 특징점이 이보다 적으면 (가려짐, 전혀 다른 곳을 봄) 이동으로 본다
    MOVE_MIN_SECONDS = 0.5   # 몇 초 동안 계속 이동 상태여야 게시할지 (사람이 잠깐 가리는 것 무시, 프레임 속도와 무관)
    FEATURE_WIDTH = 320      # 특징점을 찾을 때 줄일 폭 (프레임마다 계산하므로 속도 우선)

    def __init__(self, names, session=None, log=print):
        """session: login() 결과 (없으면 터미널에서 로그인), log: 메시지를 출력할 함수 (GUI 는 로그 창으로 보냄)"""
        self.result_prev = [0 for i in range(len(names))]
        self.log = log

        session = session or login_from_terminal()
        self.HOST = session['host']
        self.token = session['token'] # 토큰 저장
        self.user_id = session['user_id'] # Post.author 지정용

        # F1 위험 구역 상태
        self.zone = []             # 꼭짓점 [[x, y], ...] (이미지 크기에 대한 비율 0~1)
        self.zone_alerted = False  # 진입 게시를 이미 보냈는지 (구역을 벗어나야 다시 게시)
        self.zone_changed_since = None  # 진입 여부가 zone_alerted 와 달라지기 시작한 시각
        self.paused = False        # 관리자가 구역을 편집하는 동안 판정을 멈춘다
        self.load_zone()

        # F2 카메라 이동 상태
        self.orb = cv2.ORB_create(500)
        self.matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        self.reset_camera()

    def add(self, names, detected_current, save_dir, image):
        self.title = ''
        self.text = ''
        change_flag = 0 # 변화 감지 플레그
        i = 0
        while i < len(self.result_prev):
            if self.result_prev[i]==0 and detected_current[i]==1 :
                change_flag = 1
                self.title = names[i]
                self.text += names[i] + ", "
            i += 1

        self.result_prev = detected_current[:] # 객체 검출 상태 저장

        if change_flag==1:
            self.send(save_dir, image, self.title, self.text)

    # ---------- F1 위험 구역: 서버에서 받기 / 저장 ----------

    def load_zone(self):
        """F1: 시작할 때 서버에 저장된 위험 구역을 받아온다. 실패하면 구역 없이 시작한다."""
        try:
            res = requests.get(self.HOST + '/api/danger-zone/',
                               headers={'Authorization': 'Token ' + self.token},
                               timeout=REQUEST_TIMEOUT)
            res.raise_for_status()
            self.zone = res.json().get('points', [])
        except (requests.RequestException, ValueError) as e:
            self.log(f'[zone] 위험 구역을 받지 못했습니다: {e}')
            return
        self.log(f'[zone] 위험 구역: 꼭짓점 {len(self.zone)}개' if self.zone else '[zone] 지정된 위험 구역 없음')

    def save_zone(self, points):
        """F1: 관리자가 지정한 구역을 서버에 저장한다. 성공하면 None, 실패하면 이유(문자열)를 돌려준다."""
        try:
            res = requests.put(self.HOST + '/api/danger-zone/', json={'points': points},
                               headers={'Authorization': 'Token ' + self.token},
                               timeout=REQUEST_TIMEOUT)
        except requests.RequestException as e:
            return f'서버에 연결할 수 없습니다: {e}'
        if res.status_code == 403:
            return '관리자(staff) 계정만 위험 구역을 바꿀 수 있습니다.'
        if res.status_code != 200:
            return f'저장 실패 ({res.status_code}): {res.text}'
        self.zone = res.json()['points']
        self.zone_alerted = False
        self.zone_changed_since = None
        self.reset_camera()  # 지금 화면에 맞춰 구역을 정했으므로 지금 화면을 새 기준으로 삼는다
        self.log(f'[zone] 위험 구역 저장: {self.zone}')
        return None

    @staticmethod
    def is_twisted(points):
        """마주 보는 변이 교차하는지 (서버 serializers.py 와 같은 규칙)"""
        def cross(o, p, q):
            return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])

        def segments_cross(a, b, c, d):
            return cross(a, b, c) * cross(a, b, d) < 0 and cross(c, d, a) * cross(c, d, b) < 0

        p0, p1, p2, p3 = points
        return segments_cross(p0, p1, p2, p3) or segments_cross(p1, p2, p3, p0)

    # ---------- F1 위험 구역 진입 판정 ----------

    def check_zone(self, persons, save_dir, image):
        """F1: 사람의 발 위치(박스 아래쪽 가운데)가 위험 구역 안에 들어오면 '위험 구역 진입' 게시물을 보낸다.

        persons: 사람 박스 목록 [[x1, y1, x2, y2], ...] (image 픽셀 좌표)
        image: 화면에 그릴 프레임 (구역과 발 위치를 그려서 게시 이미지에도 남긴다)
        """
        if self.paused or self.camera_moved or len(self.zone) != 4:
            self.zone_changed_since = None  # 멈춘 동안의 시간이 진입 시간에 더해지지 않도록
            return  # 편집 중, 카메라가 움직여 구역이 바닥과 어긋남, 구역 미지정이면 판정하지 않음

        h, w = image.shape[:2]
        polygon = np.array([[x * w, y * h] for x, y in self.zone], dtype=np.int32)

        feet = [(int((x1 + x2) / 2), int(y2)) for x1, y1, x2, y2 in persons]
        feet_in = [cv2.pointPolygonTest(polygon, foot, False) >= 0 for foot in feet]
        inside = sum(feet_in)

        # 진입/이탈 상태가 일정 시간 계속되어야 인정 (프레임 속도와 무관)
        now = time.monotonic()
        if bool(inside) == self.zone_alerted:
            self.zone_changed_since = None
        elif self.zone_changed_since is None:
            self.zone_changed_since = now
        need = self.INTRUSION_MIN_SECONDS if inside else self.ZONE_EXIT_SECONDS
        changed = self.zone_changed_since is not None and now - self.zone_changed_since >= need
        if changed and not inside:
            self.zone_alerted = False
            self.zone_changed_since = None

        # 진입 상태면 빨간색, 아니면 노란색으로 구역 표시 (반투명 채우기 + 빗금 + 테두리)
        color = (0, 0, 255) if inside else (0, 255, 255)
        mask = np.zeros((h, w), np.uint8)
        cv2.fillPoly(mask, [polygon], 255)
        stripes = np.zeros((h, w), np.uint8)
        for k in range(-h, w, 20):
            cv2.line(stripes, (k, h), (k + h, 0), 255, 3)
        tinted = cv2.addWeighted(image, 0.7, np.full_like(image, color), 0.3, 0)
        image[mask > 0] = tinted[mask > 0]
        image[(mask > 0) & (stripes > 0)] = color
        cv2.polylines(image, [polygon], True, color, 2)
        for foot, is_in in zip(feet, feet_in):  # 발 위치는 구역 위에 그려서 가려지지 않게
            cv2.circle(image, foot, 8, (255, 255, 255), -1)
            cv2.circle(image, foot, 6, (0, 0, 255) if is_in else (0, 255, 0), -1)

        if changed and inside:
            self.zone_alerted = True
            self.zone_changed_since = None
            self.log(f'[zone] 위험 구역 진입: {inside}명')
            self.send(save_dir, image, '위험 구역 진입',
                      f'위험 구역 안에 사람 {inside}명이 감지되었습니다.', kind='intrusion')

    # ---------- F2 카메라 이동 감지 ----------

    def reset_camera(self):
        """F2: 다음 프레임을 기준 화면으로 다시 잡는다 (시작할 때, 위험 구역을 저장할 때)."""
        self.reference = None      # 기준 화면의 (특징점, 기술자)
        self.reference_since = None  # 기준 화면 후보를 고른 시각 (화면이 안정되어야 확정)
        self.reference_ready = False
        self.camera_moved = False  # 이동 게시를 이미 보냈는지 (원래 자리로 돌아와야 다시 게시)
        self.changed_since = None  # 화면 상태(이동/제자리)가 camera_moved 와 달라지기 시작한 시각

    def features(self, image):
        h, w = image.shape[:2]
        scale = self.FEATURE_WIDTH / w
        self.feature_height = int(h * scale)
        gray = cv2.cvtColor(cv2.resize(image, (self.FEATURE_WIDTH, self.feature_height)), cv2.COLOR_BGR2GRAY)
        return self.orb.detectAndCompute(gray, None)

    def camera_shift(self, keypoints, descriptors):
        """기준 화면 대비 화면 모서리가 가장 많이 움직인 거리 (화면 폭에 대한 비율). 맞는 점이 부족하면 None."""
        ref_kp, ref_des = self.reference
        if descriptors is None or len(keypoints) < self.MOVE_MIN_MATCHES:
            return None
        matches = self.matcher.match(ref_des, descriptors)
        if len(matches) < self.MOVE_MIN_MATCHES:
            return None
        src = np.float32([ref_kp[m.queryIdx].pt for m in matches])
        dst = np.float32([keypoints[m.trainIdx].pt for m in matches])
        # 이동+회전+확대만 허용하는 변환을 RANSAC 으로 구함 (움직이는 사람 위의 점은 이상치로 빠짐)
        M, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=3)
        if M is None or inliers.sum() < self.MOVE_MIN_MATCHES:
            return None
        w, h = self.FEATURE_WIDTH, self.feature_height
        corners = np.array([[0, 0, 1], [w, 0, 1], [w, h, 1], [0, h, 1]], dtype=np.float64)
        moved = corners @ M.T - corners[:, :2]  # 네 모서리가 각각 움직인 거리 (회전도 잡힘)
        return float(np.linalg.norm(moved, axis=1).max()) / w

    def check_camera(self, save_dir, image):
        """F2: 기준 화면과 특징점을 맞춰 보고, 카메라가 움직였으면 '카메라 이동' 게시물을 보낸다.

        image: 박스를 그리기 전의 원본 프레임 (그려진 박스가 특징점으로 잡히지 않도록)
        """
        if self.paused:
            self.changed_since = None
            return
        keypoints, descriptors = self.features(image)
        now = time.monotonic()
        shift = self.camera_shift(keypoints, descriptors) if self.reference else None
        moved = shift is None or shift >= self.MOVE_SHIFT

        if not self.reference_ready:
            # 웹캠은 켜진 직후 자동 노출로 밝기가 계속 바뀌므로, 화면이 MOVE_MIN_SECONDS 동안
            # 후보와 계속 맞을 때 기준 화면으로 확정한다. 화면이 아직 바뀌는 중이면 지금 프레임을 새 후보로 삼는다.
            if moved:
                enough = descriptors is not None and len(keypoints) >= self.MOVE_MIN_MATCHES * 2
                self.reference = (keypoints, descriptors) if enough else None
                self.reference_since = now
            elif now - self.reference_since >= self.MOVE_MIN_SECONDS:
                self.reference_ready = True
                self.log(f'[camera] 기준 화면 지정 (특징점 {len(self.reference[0])}개)')
            return

        if moved == self.camera_moved:
            self.changed_since = None
            return
        if self.changed_since is None:
            self.changed_since = now
        if now - self.changed_since < self.MOVE_MIN_SECONDS:
            return  # 상태가 바뀐 채로 MOVE_MIN_SECONDS 가 지나야 인정

        self.camera_moved = moved
        self.changed_since = None
        if moved:
            reason = '기준 화면과 맞는 특징점 부족' if shift is None else f'화면 {shift * 100:.1f}% 이동'
            self.log(f'[camera] 카메라 이동 감지: {reason} → 위험 구역 판정 중지')
            self.send(save_dir, image, '카메라 이동',
                      f'카메라가 움직였습니다 ({reason}). 위험 구역을 다시 지정해야 합니다.', kind='camera_moved')
        else:
            self.log('[camera] 카메라가 원래 위치로 돌아옴 → 위험 구역 판정 재개')

    def send(self, save_dir, image, title, text, kind='detect'):
        now = datetime.now()
        now.isoformat()

        today = datetime.now()
        save_path = os.getcwd() / save_dir / 'detected' / str(today.year) / str(today.month) / str(today.day)
        pathlib.Path(save_path).mkdir(parents=True, exist_ok=True)

        full_path = save_path / '{0}-{1}-{2}-{3}.jpg'.format(today.hour,today.minute,today.second,today.microsecond)

        dst = cv2.resize(image, dsize=(320, 240), interpolation=cv2.INTER_AREA)
        cv2.imwrite(full_path, dst)

        # 인증이 필요한 요청에 아래의 headers를 붙임
        headers = {'Authorization' : 'Token ' + self.token, 'Accept' : 'application/json'}

        # Post Create
        data = {
            'author' : self.user_id,
            'title' : f'[{self.POST_TAG}] {title}' if self.POST_TAG else title,
            'text' : text,
            'kind' : kind,
            'created_date' : now,
            'published_date' : now
        }
        try:
            with open(full_path, 'rb') as f:
                res = requests.post(self.HOST + '/api_root/Post/', data=data, files={'image': f},
                                    headers=headers, timeout=REQUEST_TIMEOUT)
            self.log(f'[send] {title} 게시 ({res.status_code})')
        except requests.RequestException as e:
            # 통신 실패로 검출이 멈추지 않도록 기록만 남기고 계속 진행 (이미지는 로컬에 저장됨)
            self.log(f'[send] 게시 실패, 로컬 저장만 함 {full_path}: {e}')
