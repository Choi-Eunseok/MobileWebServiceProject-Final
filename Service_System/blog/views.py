from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import render, get_object_or_404, redirect
from django.utils import timezone
from .models import DangerZone, Post
from .forms import PostForm
from rest_framework import permissions, viewsets
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.response import Response
from rest_framework.views import APIView
from .serializers import DangerZoneSerializer, PostSerializer

class LoginToken(ObtainAuthToken):
    """로그인: 토큰과 함께 user_id, username 반환 (클라이언트가 Post.author 지정에 사용)
    is_staff: Edge GUI 가 위험 구역 편집 버튼을 켤지 정하는 데 사용 (F1)"""
    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        token, _ = Token.objects.get_or_create(user=user)
        return Response({'token': token.key, 'user_id': user.pk, 'username': user.username,
                         'is_staff': user.is_staff})

class IsStaffWriteOrReadOnly(permissions.BasePermission):
    """게시물 권한: 조회는 누구나, 추가·수정·삭제는 관리자(staff)만 (Edge 계정은 staff, 조회용 계정은 조회만)"""
    def has_permission(self, request, view):
        return request.method in permissions.SAFE_METHODS or bool(request.user and request.user.is_staff)


STAFF_ONLY_MESSAGE = '관리자 계정만 글을 작성·수정할 수 있습니다. (조회용 계정은 조회만 가능)'


class blogImage(viewsets.ModelViewSet):
    """게시물 API: 목록·상세 조회는 누구나, 추가·수정·삭제는 staff만"""
    queryset = Post.objects.order_by('-pk')  # 최신 게시물이 위로 (앱 목록이 이 순서를 그대로 씀)
    serializer_class = PostSerializer
    authentication_classes = [TokenAuthentication, SessionAuthentication]  # Edge·앱은 토큰, 웹 브라우저는 세션
    permission_classes = [IsStaffWriteOrReadOnly]

def post_list(request):
    posts = Post.objects.filter(
        published_date__lte=timezone.now()
    ).order_by('-published_date')  # 최신 게시물이 위로
    return render(request, 'blog/post_list.html', {'posts': posts})

def post_detail(request, pk):
    post = get_object_or_404(Post, pk=pk)
    return render(request, 'blog/post_detail.html', {'post': post})

@login_required
def post_new(request):
    if not request.user.is_staff:
        return HttpResponseForbidden(STAFF_ONLY_MESSAGE)
    if request.method == "POST":
        form = PostForm(request.POST)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.published_date = timezone.now()
            post.save()
            return redirect('post_detail', pk=post.pk)
    else:
        form = PostForm()
    return render(request, 'blog/post_edit.html', {'form': form})

@login_required
def post_edit(request, pk):
    if not request.user.is_staff:
        return HttpResponseForbidden(STAFF_ONLY_MESSAGE)
    post = get_object_or_404(Post, pk=pk)
    if request.method == "POST":
        form = PostForm(request.POST, instance=post)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.published_date = timezone.now()
            post.save()
            return redirect('post_detail', pk=post.pk)
    else:
        form = PostForm(instance=post)
    return render(request, 'blog/post_edit.html', {'form': form})

def js_test(request):
    return render(request, 'blog/js_test.html', {})


class IsStaffOrReadOnly(permissions.BasePermission):
    """조회는 로그인한 사용자, 수정은 관리자(staff)만"""
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.method in permissions.SAFE_METHODS or request.user.is_staff


class DangerZoneAPI(APIView):
    """F1 위험 구역 API: Edge 가 시작할 때 GET 으로 받아가고, 관리자가 Edge GUI 에서 지정한 구역을 PUT 으로 저장한다."""
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsStaffOrReadOnly]

    def get(self, request):
        return Response(DangerZoneSerializer(DangerZone.get_solo()).data)

    def put(self, request):
        serializer = DangerZoneSerializer(DangerZone.get_solo(), data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
