import os
import subprocess
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
  sys.path.insert(0, CURRENT_DIR)

from video_editor import build_test_video
from youtube_uploader import upload_video


def create_placeholder_card(path, title_text, subtitle_text, width=1280, height=720):
  os.makedirs(os.path.dirname(path), exist_ok=True)
  vf = (
      f"drawbox=x=80:y=80:w={width-160}:h={height-160}:color=#D4AF37@0.35:t=2,"
      f"drawtext=text='{title_text}':fontcolor=#F5F5F5:fontsize=48:x=(w-text_w)/2:y=(h-text_h)/2-30,"
      f"drawtext=text='{subtitle_text}':fontcolor=#D4AF37:fontsize=28:x=(w-text_w)/2:y=(h-text_h)/2+35"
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


def main():
  img1 = "output/temp_scenes/card_1.png"
  img2 = "output/temp_scenes/card_2.png"

  create_placeholder_card(img1, "PERDE ARKASINDA", "KRITIK KARAR HATALARI")
  create_placeholder_card(img2, "SISTEM ANALIZI", "ABONE OLUN")

  scenes = [
      {
          "text": (
              "Büyük şirketlerin çöküşü çoğu zaman tek bir büyük felaketle"
              " değil, gözden kaçan küçük kararlarla başlar."
          ),
          "image": img1,
      },
      {
          "text": (
              "Perde Arkasında kanalının ilk otomatik test videosu başarıyla"
              " oluşturuldu. Yeni analizler için kanala abone olabilirsiniz."
          ),
          "image": img2,
      },
  ]

  video_path = build_test_video(scenes, output_mp4="output/test_video.mp4")
  description = (
      "Bu video test amaçlı olarak otomatik sistem tarafından"
      " oluşturulmuştur.\n\n"
      "Kanal: https://www.youtube.com/@perdearkasinda\n"
      "Yeni perde arkası analizleri için kanala abone olmayı"
      " unutmayın.\n\n"
      "Not: Bu video üretiminde yapay zeka destekli araçlar kullanılmıştır."
  )
  video_id = upload_video(
      video_path=video_path,
      title="Perde Arkasında - Otomatik Sistem Testi",
      description=description,
      tags=["perde arkasında", "test", "iş dünyası", "mühendislik"],
      privacy_status="private",
  )
  print(f"Yukleme tamamlandi. Video ID: {video_id}")


if __name__ == "__main__":
  main()
