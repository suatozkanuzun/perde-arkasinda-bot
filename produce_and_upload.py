import os
import sys
from pathlib import Path

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from agents_perde import run_perde_agents
from topics import pick_topic_and_flow_clips
from video_editor import (
    build_scene_clip,
    concat_and_subtitle,
    create_badge_png,
    create_fallback_card,
    fetch_pixabay_broll,
    generate_tts,
)
from youtube_uploader import upload_video


def run(mode: str) -> None:
    if os.path.exists("used_flow_clips.txt"):
        os.remove("used_flow_clips.txt")

    is_shorts = mode == "short"
    if mode not in ("short", "long"):
        raise ValueError("mode parametresi 'short' veya 'long' olmalıdır.")

    width, height = (1080, 1920) if is_shorts else (1280, 720)
    max_flow = 3 if is_shorts else 2
    flow_folder = Path("flow_clips") / ("shorts" if is_shorts else "long")

    (topic_title, default_badge), date_str, flow_clips = pick_topic_and_flow_clips(flow_folder, max_clips=max_flow)
    print(f"[{mode}] Konu: {topic_title} | Flow klip sayısı: {len(flow_clips)}")

    data = run_perde_agents(topic_title, is_shorts=is_shorts)
    scenes = data["scenes"]

    temp_dir = Path("output/temp_scenes")
    temp_dir.mkdir(parents=True, exist_ok=True)

    clip_files, scene_texts, scene_durs = [], [], []
    used_flow_clips: list[str] = []

    for idx, sc in enumerate(scenes):
        narration = sc.get("narration") or ""
        if not narration.strip():
            continue

        mp3_path = str(temp_dir / f"{mode}_v_{idx}.mp3")
        dur = generate_tts(narration, mp3_path) + 0.25

        badge_png = str(temp_dir / f"{mode}_badge_{idx}.png")
        create_badge_png(sc.get("badge", default_badge), badge_png, width, height, is_shorts=is_shorts)

        if idx < len(flow_clips):
            media_path = str(flow_clips[idx])
            is_video = True
            used_flow_clips.append(flow_clips[idx].as_posix())
            print(f"[Flow] Sahne {idx} için klip seçildi: {media_path}")
        else:
            broll_path = str(temp_dir / f"{mode}_br_{idx}.mp4")
            broll = fetch_pixabay_broll(sc.get("video_query", ""), broll_path, is_shorts=is_shorts)
            if broll:
                media_path = broll
                is_video = True
            else:
                card_png = str(temp_dir / f"{mode}_card_{idx}.png")
                create_fallback_card(card_png, topic_title, width, height)
                media_path = card_png
                is_video = False

        out_scene = str(temp_dir / f"{mode}_sc_{idx}.mp4")
        build_scene_clip(media_path, mp3_path, badge_png, dur, width, height, out_scene, is_video=is_video)
        clip_files.append(out_scene)
        scene_texts.append(narration)
        scene_durs.append(dur)

    out_mp4 = f"output/daily_{mode}.mp4"
    video_path = concat_and_subtitle(clip_files, scene_texts, scene_durs, out_mp4, width, height, is_shorts=is_shorts)

    description = (
        f"{data['description']}\n\n"
        f"Tarih: {date_str}\n"
        "Kanal: https://www.youtube.com/@PerdeArkasındalab\n\n"
        "Not: Bu video üretiminde yapay zeka destekli araçlar kullanılmıştır."
    )
    video_id = upload_video(
        video_path=video_path,
        title=data["title"],
        description=description,
        tags=data["tags"],
        privacy_status="public",
    )

    if used_flow_clips:
        Path("used_flow_clips.txt").write_text("\n".join(used_flow_clips) + "\n", encoding="utf-8")

    print(f"[{mode}] Yükleme tamamlandı. Video ID: {video_id}")
    if data.get("thumbnail_text"):
        print("Önerilen Kapak Yazısı:", data["thumbnail_text"])
    if data.get("pinned_comment"):
        print("Önerilen Sabit Yorum:", data["pinned_comment"])


if __name__ == "__main__":
    selected_mode = sys.argv[1] if len(sys.argv) > 1 else "short"
    run(selected_mode)
