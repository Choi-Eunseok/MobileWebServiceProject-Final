from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from .fcm import send_alert_notification
from .models import Post


@receiver(post_save, sender=Post)
def notify_alert_post(sender, instance, created, **kwargs):
    """F3: 위험 게시물(위험 구역 진입, 카메라 이동)이 새로 생성될 때만 푸시 알림 전송.
    일반 객체 감지 게시물과 수정(update)일 때는 보내지 않는다 (게시 경로: 웹 폼 / REST API / Edge 모두 같음)."""
    if created and instance.kind in Post.ALERT_KINDS:
        # DB 저장이 확정된 뒤에 전송
        transaction.on_commit(lambda: send_alert_notification(instance))
