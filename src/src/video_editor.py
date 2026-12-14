import asyncio
import os
import subprocess
import edge_tts

VOICE_TR = "tr-TR-AhmetNeural"


async def generate_tts(text, output_mp3):
  communicate = edge_tts.Communicate(text, VOICE_TR)
  await communicate.save(output_mp3)


def make_scene_clip(image_path, duration_sec, out_mp4, width=1280, height=720):
  frames = max(int(duration_sec * 30), 30)
  vf = (
      f"scale={width}:{height}:force_original_aspect_ratio=increase,"
      f"crop={width}:{height},"
      f"zoompan=z='min(zoom+0.0008,1.12)':d={frames}:s={width}x{height}:fps=30,"
      f"format=yuv420p"
  )
  cmd = [
      "ffmpeg",
      "-y",
      "-loop",
      "1",
      "-i",
      image_path,
      "-t",
      str(duration_sec),
      "-vf",
      vf,
      "-c:v",
      "libx264",
      "-pix_fmt",
      "yuv420p",
      out_mp4,
  ]
  subprocess.run(cmd, check=True)


def build_test_video(
    scenes, output_mp4="output/test_video.mp4", width=1280, height=720
):
  os.makedirs(os.path.dirname(output_mp4), exist_ok=True)
  temp_dir = "output/temp_scenes"
  os.makedirs(temp_dir, exist_ok=True)

  clip_files = []
  audio_files = []

  for idx, scene in enumerate(scenes):
    mp3_path = os.path.join(temp_dir, f"scene_{idx}.mp3")
    asyncio.run(generate_tts(scene["text"], mp3_path))
    audio_files.append(mp3_path)

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            mp3_path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    dur = float(probe.stdout.strip()) + 0.3

    clip_path = os.path.join(temp_dir, f"scene_{idx}.mp4")
    make_scene_clip(scene["image"], dur, clip_path, width=width, height=height)
    clip_files.append(clip_path)

  clips_list_txt = os.path.join(temp_dir, "clips.txt")
  with open(clips_list_txt, "w", encoding="utf-8") as f:
    for c in clip_files:
      f.write(f"file '{os.path.abspath(c)}'\n")

  audio_list_txt = os.path.join(temp_dir, "audio.txt")
  with open(audio_list_txt, "w", encoding="utf-8") as f:
    for a in audio_files:
      f.write(f"file '{os.path.abspath(a)}'\n")

  merged_video = os.path.join(temp_dir, "merged_video.mp4")
  merged_audio = os.path.join(temp_dir, "merged_audio.mp3")

  subprocess.run(
      [
          "ffmpeg",
          "-y",
          "-f",
          "concat",
          "-safe",
          "0",
          "-i",
          clips_list_txt,
          "-c",
          "copy",
          merged_video,
      ],
      check=True,
  )

  subprocess.run(
      [
          "ffmpeg",
          "-y",
          "-f",
          "concat",
          "-safe",
          "0",
          "-i",
          audio_list_txt,
          "-c:a",
          "libmp3lame",
          "-q:a",
          "2",
          merged_audio,
      ],
      check=True,
  )

  subprocess.run(
      [
          "ffmpeg",
          "-y",
          "-i",
          merged_video,
          "-i",
          merged_audio,
          "-c:v",
          "copy",
          "-c:a",
          "aac",
          "-shortest",
          output_mp4,
      ],
      check=True,
  )

  return output_mp4
