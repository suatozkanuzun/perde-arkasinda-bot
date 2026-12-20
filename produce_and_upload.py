import os
import subprocess
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from topics import get_daily_topic
from video_editor import build_test_video
from youtube_uploader import upload_video


VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm")


def make_card(path, title_text, subtitle_text, width, height):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    safe_title = title_text.replace("'", "").replace(":", "-")
    safe_sub = subtitle_text.replace("'", "").replace(":", "-")
    vf = (
        f"drawbox=x=60:y=60:w={width-120}:h={height-120}:color=#D4AF37@0.35:t=2,"
        f"drawtext=text='{safe_title}':fontcolor=#F5F5F5:fontsize=42:x=(w-text_w)/2:y=(h-text_h)/2-25,"
        f"drawtext=text='{safe_sub}':fontcolor=#D4AF37:fontsize=26:x=(w-text_w)/2:y=(h-text_h)/2+35"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=#141414:s={width}x{height}:d=2",
        "-vf",
        vf,
        "-frames:v",
        "1",
        path,
    ]
    subprocess.run(cmd, check=True)


def get_media_duration(path):
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def find_flow_clips(mode, max_clips):
    folder = os.path.join("flow_clips", "shorts" if mode == "short" else "long")
    if not os.path.isdir(folder):
        return []
    files = []
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith(VIDEO_EXTS):
            full = os.path.join(folder, name)
            if os.path.isfile(full) and os.path.getsize(full) > 0:
                files.append(full.replace("\\", "/"))
    return files[:max_clips]


def apply_flow_clips(base_mp4, clips, width, height, out_mp4):
    if not clips:
        return base_mp4, []

    base_dur = get_media_duration(base_mp4)
    if base_dur <= 0.5:
        return base_mp4, []

    # En fazla base_mp4 süresi kadar arka arkaya kanca (Hook) sahnelerine yerleştir
    selected = []
    cursor = 0.0
    for clip in clips:
        try:
            dur = get_media_duration(clip)
        except Exception as exc:
            print(f"[Flow] Süre okunamadı ({clip}): {exc}")
            continue
        if dur <= 0.2 or cursor >= base_dur - 0.5:
            continue
        use_dur = min(dur, base_dur - cursor)
        selected.append((clip, cursor, use_dur))
        cursor += use_dur

    if not selected:
        return base_mp4, []

    cmd = ["ffmpeg", "-y", "-i", base_mp4]
    for clip, _, _ in selected:
        cmd.extend(["-i", clip])

    filters = ["[0:v]fps=30,format=yuv420p[base]"]
    prev_label = "base"
    for idx, (_, start_t, use_dur) in enumerate(selected, start=1):
        end_t = start_t + use_dur
        v_in = f"fv{idx}"
        v_out = f"v{idx}"
        filters.append(
            f"[{idx}:v]trim=0:{use_dur:.3f},setpts=PTS-STARTPTS+{start_t:.3f}/TB,"
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps=30,format=yuv420p[{v_in}]"
        )
        filters.append(
            f"[{prev_label}][{v_in}]overlay=x=0:y=0:eof_action=pass:"
            f"enable='between(t,{start_t:.3f},{end_t:.3f})'[{v_out}]"
        )
        prev_label = v_out

    cmd.extend([
        "-filter_complex",
        ";".join(filters),
        "-map",
        f"[{prev_label}]",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        out_mp4,
    ])
    subprocess.run(cmd, check=True)
    return out_mp4, [c for c, _, _ in selected]


def run(mode):
    topic, date_str = get_daily_topic()
    os.makedirs("output/temp_scenes", exist_ok=True)

    # Eski geçici listeyi temizle
    if os.path.exists("used_flow_clips.txt"):
        os.remove("used_flow_clips.txt")

    if mode == "short":
        width, height = 1080, 1920
        img1 = "output/temp_scenes/s1.png"
        img2 = "output/temp_scenes/s2.png"
        make_card(img1, "PERDE ARKASINDA", "KIRILMA ANI", width, height)
        make_card(img2, "ANALIZ", "ABONE OLUN", width, height)

        scenes = [
            {"text": f"{topic['short_hook']} {topic['short_body']}", "image": img1},
            {"text": topic["outro_cta"], "image": img2},
        ]
        title = f"{topic['title_base']} #Shorts"
        base_mp4 = "output/daily_short_base.mp4"
        final_mp4 = "output/daily_short.mp4"
        max_flow = 3

    elif mode == "long":
        width, height = 1280, 720
        img1 = "output/temp_scenes/l1.png"
        img2 = "output/temp_scenes/l2.png"
        make_card(img1, "PERDE ARKASINDA", topic["title_base"], width, height)
        make_card(img2, "DERIN ANALIZ", "ABONE OLUN", width, height)

        scenes = [
            {"text": topic["long_script"], "image": img1},
            {"text": topic["outro_cta"], "image": img2},
        ]
        title = f"Perde Arkasında: {topic['title_base']}"
        base_mp4 = "output/daily_long_base.mp4"
        final_mp4 = "output/daily_long.mp4"
        max_flow = 2
    else:
        raise ValueError("mode parametresi 'short' veya 'long' olmalidir.")

    video_path = build_test_video(
        scenes, output_mp4=base_mp4, width=width, height=height
    )

    flow_clips = find_flow_clips(mode, max_clips=max_flow)
    used_clips = []
    if flow_clips:
        print(f"[Flow] {len(flow_clips)} klip bulundu: {flow_clips}")
        try:
            video_path, used_clips = apply_flow_clips(
                video_path, flow_clips, width, height, final_mp4
            )
            print(f"[Flow] Videoya eklendi: {used_clips}")
        except Exception as exc:
            print(f"[Flow] Hata oluştu, Flow olmadan devam ediliyor: {exc}")
            used_clips = []
            video_path = base_mp4

    description = (
        f"Tarih: {date_str}\n"
        f"Konu: {topic['title_base']}\n\n"
        f"{topic['outro_cta']}\n"
        "Kanal: https://www.youtube.com/@PerdeArkasındalab\n\n"
        "Not: Bu video üretiminde yapay zeka destekli araçlar kullanılmıştır."
    )
    video_id = upload_video(
        video_path=video_path,
        title=title,
        description=description,
        tags=[
            "perde arkasında",
            "iş dünyası",
            "mühendislik",
            "karar analizi",
            "shorts",
        ],
        privacy_status="public",
    )

    # Sadece yükleme başarılı olursa kullanılan klipleri taşıma listesine yaz
    if used_clips:
        with open("used_flow_clips.txt", "w", encoding="utf-8") as f:
            for path in used_clips:
                f.write(path + "\n")

    print(f"[{mode}] Yukleme tamamlandi. Video ID: {video_id}")


if __name__ == "__main__":
    selected_mode = sys.argv[1] if len(sys.argv) > 1 else "short"
    run(selected_mode)
