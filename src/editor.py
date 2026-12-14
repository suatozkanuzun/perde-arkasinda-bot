import math
import os
import re
import struct
import subprocess
import wave
from PIL import Image, ImageDraw, ImageFont
from src.media import probe_media_duration


def _find_font_path() -> str | None:
  candidates = [
      "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
      "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
      "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
  ]
  for p in candidates:
    if os.path.exists(p):
      return p
  return None


def _escape_subtitle_path(srt_path: str) -> str:
  abs_path = os.path.abspath(srt_path).replace("\\", "/")
  abs_path = abs_path.replace(":", "\\:")
  abs_path = abs_path.replace("'", "\\'")
  return abs_path


def _create_badge_png(
    label: str, width: int, height: int, out_png: str, is_vertical: bool
) -> str:
  """Pillow ile kenardan asla taşmayan şık altın/lacivert bilgi kartı üretir."""
  os.makedirs(os.path.dirname(out_png), exist_ok=True)
  ov = Image.new("RGBA", (width, height), (0, 0, 0, 0))
  draw = ImageDraw.Draw(ov)

  txt = re.sub(r"[\r\n]+", " ", (label or "")).strip().upper()[:42]
  if not txt:
    ov.save(out_png, "PNG")
    return out_png

  font_path = _find_font_path()
  font_size = 34 if is_vertical else 28
  max_box_w = int(width * 0.86)

  while font_size >= 18:
    font = ImageFont.truetype(font_path, font_size) if font_path else ImageFont.load_default()
    bb = draw.textbbox((0, 0), txt, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    if tw + 56 <= max_box_w or not font_path:
      break
    font_size -= 2

  px, py = 24, 14
  box_w = tw + px * 2
  box_h = th + py * 2
  x0 = (width - box_w) // 2 if is_vertical else 54
  y0 = 140 if is_vertical else 52
  x1 = x0 + box_w
  y1 = y0 + box_h

  draw.rounded_rectangle(
      [x0, y0, x1, y1],
      radius=10,
      fill=(10, 13, 18, 220),
      outline=(229, 184, 75, 240),
      width=3,
  )
  draw.rectangle([x0, y0 + 6, x0 + 8, y1 - 6], fill=(229, 184, 75, 255))
  draw.text((x0 + px + 4, y0 + py - 2), txt, font=font, fill=(245, 247, 250, 255))
  ov.save(out_png, "PNG")
  return out_png


def _fallback_card(card_path: str, width: int, height: int) -> str:
  os.makedirs(os.path.dirname(card_path), exist_ok=True)
  im = Image.new("RGB", (width, height), (16, 26, 46))
  im.save(card_path, "JPEG", quality=90)
  return card_path


def _generate_dark_bgm(duration_sec: float, out_wav: str) -> str:
  os.makedirs(os.path.dirname(out_wav), exist_ok=True)
  sr = 22050
  total = int((duration_sec + 1.0) * sr)
  chords = [
      (73.42, 146.83, 220.00, 261.63),
      (58.27, 116.54, 174.61, 233.08),
      (49.00, 98.00, 146.83, 196.00),
      (55.00, 110.00, 164.81, 220.00),
  ]
  raw_wav = out_wav + ".raw.wav"
  with wave.open(raw_wav, "w") as wf:
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(sr)
    buf = bytearray()
    for n in range(total):
      t = n / sr
      f = chords[int(t // 8.0) % len(chords)]
      pulse = 0.65 + 0.35 * math.sin(2.0 * math.pi * (65.0 / 60.0) * t)
      val = (
          0.45 * math.sin(2.0 * math.pi * f[0] * t)
          + 0.25 * math.sin(2.0 * math.pi * f[1] * t)
          + 0.18 * math.sin(2.0 * math.pi * f[2] * t) * pulse
          + 0.12 * math.sin(2.0 * math.pi * f[3] * t)
      )
      env = min(1.0, t / 1.5, max(0.0, (duration_sec - t) / 1.5))
      buf.extend(struct.pack("<h", max(-32767, min(32767, int(val * env * 12000)))))
    wf.writeframes(bytes(buf))

  subprocess.run(
      [
          "ffmpeg", "-y", "-i", raw_wav,
          "-af", "lowpass=f=380,aecho=0.8:0.88:60:0.35,aresample=44100",
          "-ac", "2", out_wav,
      ],
      check=True,
  )
  if os.path.exists(raw_wav):
    os.remove(raw_wav)
  return out_wav


def _render_single_scene(
    scene_index: int,
    media_info: dict | None,
    audio_path: str,
    srt_path: str,
    duration_sec: float,
    out_scene_path: str,
    width: int,
    height: int,
    on_screen_text: str = "",
) -> str:
  os.makedirs(os.path.dirname(out_scene_path), exist_ok=True)
  dur = max(1.0, float(duration_sec))
  is_vertical = height > width
  fps = 25

  media_path = media_info.get("path") if media_info else None
  media_kind = media_info.get("kind") if media_info else None

  if not media_path or not os.path.exists(media_path):
    media_path = _fallback_card(
        os.path.join(os.path.dirname(out_scene_path), f"fb_{scene_index}.jpg"),
        width,
        height,
    )
    media_kind = "image"

  if media_kind == "video":
    in_args = ["-stream_loop", "-1", "-i", media_path]
    base_visual = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps},vignette=PI/5,"
        f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,format=rgba[vbg]"
    )
  else:
    frames = max(25, int(round(dur * fps)))
    m = scene_index % 4
    if m == 0:
      zp = f"zoompan=z='min(zoom+0.0007,1.14)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
    elif m == 1:
      zp = f"zoompan=z='if(lte(zoom,1.0),1.14,max(1.001,zoom-0.0007))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
    elif m == 2:
      zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*(on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
    else:
      zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"

    in_args = ["-loop", "1", "-i", media_path]
    base_visual = (
        f"[0:v]scale={width*2}:{height*2}:force_original_aspect_ratio=increase,"
        f"crop={width*2}:{height*2},{zp},vignette=PI/5,"
        f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,format=rgba[vbg]"
    )

  overlay_png = os.path.join(os.path.dirname(out_scene_path), f"badge_{scene_index}.png")
  _create_badge_png(on_screen_text, width, height, overlay_png, is_vertical)

  styled_visual = (
      f"{base_visual};"
      f"[2:v]format=rgba[ov];"
      f"[vbg][ov]overlay=0:0:enable='between(t,0.2,4.0)',format=yuv420p[vbanner]"
  )
  last_v = "[vbanner]"

  if srt_path and os.path.exists(srt_path):
    esc_srt = _escape_subtitle_path(srt_path)
    sub_fontsize = 24 if is_vertical else 22
    margin_v = 120 if is_vertical else 48
    force_style = (
        f"FontName=DejaVu Sans,FontSize={sub_fontsize},Bold=1,"
        f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H80000000,"
        f"BorderStyle=1,Outline=3,Shadow=1,MarginV={margin_v}"
    )
    filter_complex = (
        f"{styled_visual};"
        f"{last_v}subtitles='{esc_srt}':force_style='{force_style}'[vout]"
    )
    v_map = "[vout]"
  else:
    filter_complex = styled_visual
    v_map = last_v

  cmd = [
      "ffmpeg",
      "-y",
      *in_args,
      "-i",
      audio_path,
      "-loop",
      "1",
      "-i",
      overlay_png,
      "-filter_complex",
      filter_complex,
      "-map",
      v_map,
      "-map",
      "1:a:0",
      "-c:v",
      "libx264",
      "-preset",
      "veryfast",
      "-crf",
      "21",
      "-pix_fmt",
      "yuv420p",
      "-c:a",
      "aac",
      "-b:a",
      "160k",
      "-t",
      f"{dur:.3f}",
      out_scene_path,
  ]
  subprocess.run(cmd, check=True)
  return out_scene_path


def _concat_scenes(scene_paths: list[str], concat_out: str) -> str:
  os.makedirs(os.path.dirname(concat_out), exist_ok=True)
  list_file = concat_out + ".txt"
  with open(list_file, "w", encoding="utf-8") as f:
    for p in scene_paths:
      safe_p = os.path.abspath(p).replace("'", "'\\''")
      f.write(f"file '{safe_p}'\n")

  cmd = [
      "ffmpeg",
      "-y",
      "-f",
      "concat",
      "-safe",
      "0",
      "-i",
      list_file,
      "-c",
      "copy",
      concat_out,
  ]
  subprocess.run(cmd, check=True)
  return concat_out


def _mix_background_music(
    video_path: str,
    music_path: str,
    final_path: str,
    music_volume: float = 0.12,
) -> str:
  total_dur = probe_media_duration(video_path)
  if not music_path or not os.path.exists(music_path):
    music_path = _generate_dark_bgm(total_dur, os.path.join(os.path.dirname(final_path), "auto_bgm.wav"))

  cmd = [
      "ffmpeg",
      "-y",
      "-i",
      video_path,
      "-stream_loop",
      "-1",
      "-i",
      music_path,
      "-filter_complex",
      (
          f"[1:a]volume={music_volume},atrim=duration={total_dur:.3f},asetpts=PTS-STARTPTS[bgm];"
          f"[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]"
      ),
      "-map",
      "0:v:0",
      "-map",
      "[aout]",
      "-c:v",
      "copy",
      "-c:a",
      "aac",
      "-b:a",
      "160k",
      final_path,
  ]
  subprocess.run(cmd, check=True)
  return final_path


def assemble_video(
    scenes_data: list[dict],
    output_mp4: str,
    width: int,
    height: int,
    work_dir: str,
    music_path: str | None = "assets/music/dark_documentary.mp3",
    music_volume: float = 0.12,
) -> tuple[str, float]:
  rendered_parts: list[str] = []
  for idx, sc in enumerate(scenes_data, start=1):
    part_path = os.path.join(work_dir, f"scene_{idx:02d}.mp4")
    _render_single_scene(
        scene_index=idx,
        media_info=sc.get("media_info"),
        audio_path=sc["audio_path"],
        srt_path=sc.get("srt_path", ""),
        duration_sec=sc["duration"],
        out_scene_path=part_path,
        width=width,
        height=height,
        on_screen_text=sc.get("on_screen_text", ""),
    )
    rendered_parts.append(part_path)

  raw_merged = os.path.join(work_dir, "merged_raw.mp4")
  _concat_scenes(rendered_parts, raw_merged)
  _mix_background_music(raw_merged, music_path or "", output_mp4, music_volume)

  total_duration = probe_media_duration(output_mp4)
  return output_mp4, total_duration
