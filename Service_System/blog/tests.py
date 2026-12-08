from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import DangerZone

ZONE_URL = '/api/danger-zone/'
QUAD = [[0.3, 0.5], [0.6, 0.5], [0.8, 0.95], [0.1, 0.95]]  # 바닥을 원근으로 본 사다리꼴


@override_settings(FCM_ENABLED=False)
class DangerZoneAPITest(TestCase):
    """F1 위험 구역 API: 조회 권한, 수정 권한(staff), 입력 검증"""

    def setUp(self):
        self.viewer = User.objects.create_user('viewer', password='pw')               # 일반 계정
        self.admin = User.objects.create_user('boss', password='pw', is_staff=True)  # 관리자
        self.client = APIClient()

    def auth(self, user):
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + Token.objects.create(user=user).key)

    def test_login_reports_is_staff(self):
        for user, expected in ((self.viewer, False), (self.admin, True)):
            res = self.client.post('/api-token-auth/', {'username': user.username, 'password': 'pw'})
            self.assertEqual(res.status_code, 200)
            self.assertIs(res.json()['is_staff'], expected)

    def test_requires_login(self):
        self.assertEqual(self.client.get(ZONE_URL).status_code, 401)

    def test_user_without_permission_can_read_but_not_write(self):
        self.auth(self.viewer)
        res = self.client.get(ZONE_URL)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['points'], [])
        self.assertEqual(self.client.put(ZONE_URL, {'points': QUAD}, format='json').status_code, 403)

    def test_admin_saves_zone(self):
        self.auth(self.admin)
        res = self.client.put(ZONE_URL, {'points': QUAD}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(DangerZone.get_solo().points, QUAD)

    def test_rejects_invalid_points(self):
        self.auth(self.admin)
        for bad in ([[0.1, 0.1], [0.2, 0.2], [0.3, 0.3]],              # 꼭짓점 3개
                    [[0.1, 0.1], [0.5, 0.1], [1.5, 0.5], [0.1, 0.5]],  # 범위 밖
                    [[0.1, 0.1], [0.5], [0.5, 0.5], [0.1, 0.5]],       # 형식 오류
                    [[0.1, 0.1], ['a', 0.1], [0.5, 0.5], [0.1, 0.5]],  # 숫자 아님
                    [[0.1, 0.1], [0.5, 0.5], [0.5, 0.1], [0.1, 0.5]]):  # 변이 교차(나비 모양)
            res = self.client.put(ZONE_URL, {'points': bad}, format='json')
            self.assertEqual(res.status_code, 400, bad)
        self.assertEqual(DangerZone.get_solo().points, [])
