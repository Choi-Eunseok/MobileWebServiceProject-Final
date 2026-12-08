package com.example.photoviewer;

import android.graphics.Bitmap;
import android.view.View;
import android.widget.TextView;

// 서버에서 받은 Post 1개 (id, 제목, 내용, 이미지, 종류, 발생 시각)
public class PostItem {
    // 서버 Post.kind 값 (F1 위험 구역 진입, F2 카메라 이동)
    public static final String KIND_INTRUSION = "intrusion";
    public static final String KIND_CAMERA_MOVED = "camera_moved";

    public final int id;
    public final String title;
    public final String text;
    public final Bitmap image;
    public final String kind;
    public final String time;   // 발생 시각 "2026-12-08 17:57:56" (서버 created_date, 한국 시간)

    public PostItem(int id, String title, String text, Bitmap image, String kind, String time) {
        this.id = id;
        this.title = title;
        this.text = text;
        this.image = image;
        this.kind = kind;
        this.time = time;
    }

    // 게시물 종류 표시: 위험 구역 진입은 빨강, 카메라 이동은 주황, 일반 감지는 숨김
    public void showKind(TextView badge) {
        if (KIND_INTRUSION.equals(kind)) {
            badge.setText(R.string.kind_intrusion);
            badge.setBackgroundResource(R.color.intrusion);
        } else if (KIND_CAMERA_MOVED.equals(kind)) {
            badge.setText(R.string.kind_camera_moved);
            badge.setBackgroundResource(R.color.camera_moved);
        } else {
            badge.setVisibility(View.GONE);
            return;
        }
        badge.setVisibility(View.VISIBLE);
    }
}
