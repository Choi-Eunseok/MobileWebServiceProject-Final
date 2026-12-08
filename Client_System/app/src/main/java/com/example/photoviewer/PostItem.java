package com.example.photoviewer;

import android.graphics.Bitmap;

// 서버에서 받은 Post 1개 (id, 제목, 내용, 이미지, 종류)
public class PostItem {
    // 서버 Post.kind 값 (F1)
    public static final String KIND_INTRUSION = "intrusion";

    public final int id;
    public final String title;
    public final String text;
    public final Bitmap image;
    public final String kind;

    public PostItem(int id, String title, String text, Bitmap image, String kind) {
        this.id = id;
        this.title = title;
        this.text = text;
        this.image = image;
        this.kind = kind;
    }

    // 위험 구역 진입 게시물인지
    public boolean isIntrusion() {
        return KIND_INTRUSION.equals(kind);
    }
}
