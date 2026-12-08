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

데이터 흐름: Edge(웹캠) → HTTP POST `/api_root/Post/` → Service(Django) → HTTP GET `/api_root/Post/` → Client(Android), 새 게시물이 생기면 Service → FCM(토픽 `new_post`) → Client

## 환경변수

비밀번호, 키 파일은 저장소에 올리지 않는다. 아래 이름의 환경변수로 설정한다 (값은 적지 않음).

| 시스템 | 이름 | 필수 | 설명 |
|---|---|---|---|
| Service | `DJANGO_SECRET_KEY` | O | Django 비밀 키. 없으면 서버가 시작되지 않음 |
| Service | `FCM_CREDENTIALS` | | Firebase 서비스 계정 키(JSON) 경로. 없으면 `Service_System/*firebase-adminsdk*.json`을 찾음 |
| Service | `FCM_ENABLED` | | `0`이면 푸시 알림을 보내지 않음 (기본 `1`) |
| Edge | `EDGE_USERNAME` | O | 게시에 사용할 Django 계정 |
| Edge | `EDGE_PASSWORD` | O | 위 계정의 비밀번호 |
| Edge | `SERVICE_HOST` | | 서버 주소 (기본 `https://eunseokchoi.pythonanywhere.com/`) |

Edge는 `Edge_System/.env` 파일에서 자동으로 읽는다 (`.env.example` 참고).
Client는 Firebase 콘솔에서 받은 `google-services.json`을 `Client_System/app/`에 넣어야 빌드된다.

## 실행 방법

### 1. Service System (Django)

```bash
cd Service_System
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
export DJANGO_SECRET_KEY='<비밀 키>'
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

비밀 키 만들기:

```bash
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

PythonAnywhere에서는 Web 탭의 WSGI 설정 파일에서 settings를 불러오기 전에 `os.environ['DJANGO_SECRET_KEY'] = '...'`를 설정한다.

주요 주소

| 주소 | 설명 |
|---|---|
| `/` | 게시물 목록 (웹) |
| `/admin/` | 관리자 |
| `/api-token-auth/` | POST `username`, `password` → `token`, `user_id` |
| `/api_root/Post/` | 게시물 목록 조회(GET), 게시(POST), 헤더 `Authorization: Token <token>` |

### 2. Edge System (YOLOv5)

```bash
cd Edge_System
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # EDGE_USERNAME, EDGE_PASSWORD 입력
python detect.py --source 0
```

`--source 0`은 웹캠. 객체가 새로 나타나면 이미지를 `runs/detect/.../detected/`에 저장하고 서버에 게시한다.

### 3. Client System (Android)

1. Android Studio에서 `Client_System` 폴더를 연다.
2. `google-services.json`을 `Client_System/app/`에 넣는다.
3. 서버 주소는 `MainActivity.java`의 `site_url`에서 바꾼다.
4. 에뮬레이터나 기기에서 실행하고 Django 계정으로 로그인한다.
