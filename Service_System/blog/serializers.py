from blog.models import DangerZone, Post
from rest_framework import serializers

class PostSerializer(serializers.ModelSerializer):
    class Meta:
        model = Post
        fields = ('id', 'author', 'title', 'text', 'created_date', 'published_date', 'image', 'kind')


def _segments_cross(a, b, c, d):
    """선분 ab 와 cd 가 서로 교차하는지 (외적 부호 비교)"""
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    return (cross(a, b, c) * cross(a, b, d) < 0) and (cross(c, d, a) * cross(c, d, b) < 0)


class DangerZoneSerializer(serializers.ModelSerializer):
    """위험 구역 검증: 자유형 사각형(꼭짓점 4개), 각 점은 [x, y] 이고 0~1 범위, 변끼리 꼬이지 않아야 함"""
    NUM_POINTS = 4

    class Meta:
        model = DangerZone
        fields = ('points', 'updated_at')
        read_only_fields = ('updated_at',)

    def validate_points(self, value):
        if not isinstance(value, list) or len(value) != self.NUM_POINTS:
            raise serializers.ValidationError(f'꼭짓점은 {self.NUM_POINTS}개여야 합니다.')
        points = []
        for p in value:
            if not isinstance(p, (list, tuple)) or len(p) != 2:
                raise serializers.ValidationError('각 꼭짓점은 [x, y] 형식이어야 합니다.')
            try:
                x, y = float(p[0]), float(p[1])
            except (TypeError, ValueError):
                raise serializers.ValidationError('좌표는 숫자여야 합니다.')
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise serializers.ValidationError('좌표는 이미지 크기에 대한 비율(0~1)이어야 합니다.')
            points.append([round(x, 4), round(y, 4)])
        # 마주 보는 변이 교차하면 나비(⋈) 모양이라 안/밖 판정이 모호하므로 거부
        p0, p1, p2, p3 = points
        if _segments_cross(p0, p1, p2, p3) or _segments_cross(p1, p2, p3, p0):
            raise serializers.ValidationError('변이 서로 교차합니다. 꼭짓점 순서를 확인하세요.')
        return points
