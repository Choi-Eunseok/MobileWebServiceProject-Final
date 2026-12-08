package com.example.photoviewer;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.widget.TextView;
import androidx.recyclerview.widget.RecyclerView;
import java.util.List;

public class ImageAdapter extends RecyclerView.Adapter<ImageAdapter.ImageViewHolder> {
    public interface OnItemClickListener {
        void onItemClick(PostItem post);
    }

    private final List<PostItem> postList;
    private final OnItemClickListener listener;

    public ImageAdapter(List<PostItem> postList, OnItemClickListener listener) { // 생성자에서 게시물 목록 입력
        this.postList = postList;
        this.listener = listener;
    }

    @Override
    public ImageViewHolder onCreateViewHolder(ViewGroup parent, int viewType) {
        // 이미지 항목을 나타낼 뷰 생성
        View view = LayoutInflater.from(parent.getContext()).inflate(R.layout.item_image, parent, false);
        return new ImageViewHolder(view);
    }

    @Override
    public void onBindViewHolder(ImageViewHolder holder, int position) {
        // 해당 위치의 게시물을 뷰에 설정
        PostItem post = postList.get(position);
        holder.imageView.setImageBitmap(post.image);
        post.showKind(holder.kindView);   // F1, F2
        holder.timeView.setText(post.time);
        holder.itemView.setOnClickListener(v -> listener.onItemClick(post));
    }

    @Override
    public int getItemCount() {
        return postList.size();
    }

    public static class ImageViewHolder extends RecyclerView.ViewHolder {
        ImageView imageView;
        TextView kindView;
        TextView timeView;
        public ImageViewHolder(View itemView) {
            super(itemView);
            imageView = itemView.findViewById(R.id.imageViewItem); // item_image.xml에 있는 ImageView
            kindView = itemView.findViewById(R.id.text_item_kind);  // 게시물 종류 표시
            timeView = itemView.findViewById(R.id.text_item_time);  // 발생 시각
        }
    }
}
