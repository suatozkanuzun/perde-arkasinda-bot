import os
import subprocess
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
  sys.path.insert(0, CURRENT_DIR)

from topics import get_daily_topic
from video_editor import build_test_video
from youtube_uploader import upload_video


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


def run(mode):
  topic, date_str = get_daily_topic()
  os.makedirs("output/temp_scenes", exist_ok=True)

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
    out_mp4 = "output/daily_short.mp4"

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
    out_mp4 = "output/daily_long.mp4"
  else:
    raise ValueError("mode parametresi 'short' veya 'long' olmalidir.")

  video_path = build_test_video(
      scenes, output_mp4=out_mp4, width=width, height=height
  )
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
  print(f"[{mode}] Yukleme tamamlandi. Video ID: {video_id}")


if __name__ == "__main__":
  selected_mode = sys.argv[1] if len(sys.argv) > 1 else "short"
  run(selected_mode)
