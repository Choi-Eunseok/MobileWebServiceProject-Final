# 끼임사고 예방을 위한 위험구역 침입 알림 서비스

Mobile/WebService Project FinalTerm

- 서비스 URL, 조회용 계정: [`url.txt`](url.txt)
- 보고서: `FinalTerm 보고서.pptx`

## 폴더 구성

| 폴더 | 내용 | 실행 환경 |
|---|---|---|
| `Edge_System/` | YOLOv5 객체 검출 + Change Detection, 서버에 게시 (`detect.py`, `changedetection.py`) | Python 3.11 |
| `Service_System/` | Django 이미지 블로그, 토큰 로그인, REST API, FCM 푸시 알림 | Python 3.12, PythonAnywhere |
| `Client_System/` | Android 앱 (게시물 목록·상세, 로그인, 푸시 수신) | Android Studio, minSdk 29 |

데이터 흐름: Edge(웹캠) → HTTP POST `/api_root/Post/` → Service(Django) → HTTP GET `/api_root/Post/` → Client(Android), 위험 게시물(위험 구역 진입, 카메라 이동)이 생기면 Service → FCM(토픽 `danger_alert`) → Client

## 환경변수

비밀번호, 키 파일은 저장소에 올리지 않는다. 아래 이름의 환경변수로 설정한다 (값은 적지 않음).

| 시스템 | 이름 | 필수 | 설명 |
|---|---|---|---|
| Service | `DJANGO_SECRET_KEY` | O | Django 비밀 키. 없으면 서버가 시작되지 않음 |
| Service | `FCM_CREDENTIALS` | | Firebase 서비스 계정 키(JSON) 경로. 없으면 `Service_System/*firebase-adminsdk*.json`을 찾음 |
| Service | `FCM_ENABLED` | | `0`이면 푸시 알림을 보내지 않음 (기본 `1`) |
| Edge | `SERVICE_HOST` | | 서버 주소 기본값 (기본 `https://eunseokchoi.pythonanywhere.com`, 로그인 화면에서 바꿀 수 있음) |
| Edge | `POST_TAG` | | 게시물 제목 앞에 붙일 식별 문자열 (예: 학번 뒤 4자리) |

Service와 Edge 모두 각 폴더의 `.env` 파일에서 자동으로 읽는다 (`Service_System/.env.example`, `Edge_System/.env.example` 참고).
`.env`는 `.gitignore`에 들어 있어 저장소에 올라가지 않는다.
Edge 계정 정보는 저장하지 않고 실행할 때 로그인한다 (토큰은 메모리에만 두고 종료하면 버림).
Client는 Firebase 콘솔에서 받은 `google-services.json`을 `Client_System/app/`에 넣어야 빌드된다.

## 실행 방법

### 1. Service System (Django)

```bash
cd Service_System
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # DJANGO_SECRET_KEY 입력
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

비밀 키 만들기:

```bash
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

PythonAnywhere에서도 서버의 `Service_System/.env`에 같은 형식으로 적으면 웹 서버(WSGI)와 `manage.py` 명령이 모두 읽는다. 수정 후 Web 탭에서 Reload 한다.

주요 주소

| 주소 | 설명 |
|---|---|
| `/` | 게시물 목록 (웹) |
| `/admin/` | 관리자 |
| `/api-token-auth/` | POST `username`, `password` → `token`, `user_id`, `username`, `is_staff` |
| `/api_root/Post/` | 게시물 목록·상세 조회(GET, 로그인 불필요), 게시·수정·삭제(POST/PUT/PATCH/DELETE, 헤더 `Authorization: Token <token>`, 관리자 `is_staff` 계정만. 조회용 계정은 403) |
| `/api/danger-zone/` | 위험 구역 조회(GET, 로그인), 저장(PUT, 관리자 `is_staff`) |

### 2. Edge System (YOLOv5)

```bash
cd Edge_System
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 필요하면 SERVICE_HOST, POST_TAG 입력
python edge_app.py
```

`edge_app.py` (GUI)

1. 로그인 화면에서 서버 주소, 아이디, 비밀번호를 입력한다.
2. [감지 시작]: 카메라 소스(`0` = 웹캠)의 실시간 화면에서 YOLOv5로 검출한다.
   - 객체가 새로 나타나면 게시한다 (기존 change detection).
   - 사람의 발 위치(박스 아래쪽 가운데)가 위험 구역 안에 0.3초 이상 계속 있으면 "위험 구역 진입" 게시물을 올린다.
   - 카메라가 기준 화면에서 움직이면(ORB 특징점 매칭, 화면 모서리가 폭의 5% 이상 어긋난 상태가 0.5초 이상 계속) "카메라 이동" 게시물을 올리고, 구역이 바닥과 어긋났으므로 진입 판정을 멈춘다. 원래 위치로 0.5초 이상 돌아오면 다시 판정한다.
   - 게시한 이미지는 `runs/edge_app/detected/`에도 저장한다.
3. [구역 편집] (관리자 계정만): 실시간 화면 위의 꼭짓점 4개를 끌어 바닥 영역에 맞추고 [저장]한다. 편집하는 동안에는 진입 판정을 멈춘다. 변이 교차하면 저장하지 않는다. 저장하면 그때 화면이 카메라 이동 감지의 새 기준 화면이 된다.

GUI 없이 기본 change detection만 실행할 때 (아이디/비밀번호를 터미널에서 입력):

```bash
python detect.py --source 0
```

### 3. Client System (Android)

1. Android Studio에서 `Client_System` 폴더를 연다.
2. (선택) 푸시 알림까지 쓰려면 Firebase 콘솔에서 받은 `google-services.json`을 `Client_System/app/`에 넣는다. API 키가 들어 있어 저장소에는 올리지 않았다. 파일이 없어도 빌드되고 목록·상세·로그인은 동작하며, 푸시 알림만 꺼진다.
3. 서버 주소는 `MainActivity.java`의 `site_url`에서 바꾼다.
4. 에뮬레이터나 기기에서 실행하고 조회용 계정(일반 계정, `url.txt` 참고)으로 로그인한다. 위험 구역 편집은 Edge에서 관리자(`is_staff`) 계정으로만 가능하다.
