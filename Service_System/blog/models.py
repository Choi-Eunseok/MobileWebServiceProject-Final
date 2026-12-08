from django.db import models
from django.utils import timezone

class Post(models.Model):
    # 게시물 종류: 기존 객체 변화 감지 / 위험 구역 진입(F1) / 카메라 이동(F2)
    KIND_DETECT = 'detect'
    KIND_INTRUSION = 'intrusion'
    KIND_CAMERA_MOVED = 'camera_moved'
    KIND_CHOICES = [
        (KIND_DETECT, '객체 감지'),
        (KIND_INTRUSION, '위험 구역 진입'),
        (KIND_CAMERA_MOVED, '카메라 이동'),
    ]
    ALERT_KINDS = (KIND_INTRUSION, KIND_CAMERA_MOVED)  # F3: 이 종류만 푸시 알림을 보낸다

    author = models.ForeignKey('auth.User', on_delete=models.CASCADE)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default=KIND_DETECT)
    title = models.CharField(max_length=200)
    text = models.TextField()
    created_date = models.DateTimeField(default=timezone.now)
    published_date = models.DateTimeField(blank=True, null=True)
    image = models.ImageField(upload_to='blog_image/%Y/%m/%d/', default='blog_image/default_error.png')

    def publish(self):
        self.published_date = timezone.now()
        self.save()

    def __str__(self):
        return self.title


class DangerZone(models.Model):
    """관리자가 현장 Edge 실시간 화면에서 지정한 위험 구역 (F1). 카메라가 하나라 한 행(pk=1)만 사용한다.

    points: 꼭짓점 목록 [[x, y], ...], 이미지 크기에 대한 비율(0~1).
    비율로 저장해 Edge 카메라 해상도와 게시 이미지 크기(320x240)가 달라도 같은 위치를 가리킨다.
    """
    points = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_solo(cls):
        zone, _ = cls.objects.get_or_create(pk=1)
        return zone

    def __str__(self):
        return f'위험 구역 (꼭짓점 {len(self.points)}개)'