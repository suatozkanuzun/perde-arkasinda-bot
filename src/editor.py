import os
import re
import subprocess
from src.media import probe_media_duration

FONT_PATH = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"


def _escape_drawtext(text: str) -> str:
  cleaned = text or ""
  cleaned = cleaned.replace("\\", "/")
  cleaned = cleaned.replace("'", "’")
  cleaned = cleaned.replace(":", " -")
  cleaned = cleaned.replace("%", " yüzde")
  cleaned = re.sub(r"[\r\n]+", " ", cleaned).strip()
  return cleaned


def _escape_subtitle_path(srt_path: str) -> str:
  abs_path = os.path.abspath(srt_path).replace("\\", "/")
  abs_path = abs_path.replace(":", "\\:")
  abs_path = abs_path.replace("'", "\\'")
  return abs_path


def _fallback_card(card_path: str, width: int, height: int, label: str) -> str:
  os.makedirs(os.path.dirname(card_path), exist_ok=True)
  safe_label = _escape_drawtext(label)[:55]
  font_arg = f":fontfile={FONT_PATH}" if os.path.exists(FONT_PATH) else ""
  vf = (
      f"color=c=#0A0D12:s={width}x{height}:d=1,"
      f"drawbox=x=0:y=0:w={width}:h={height}:color=#101A2E@0.55:t=fill,"
      f"drawbox=x=48:y=48:w={width-96}:h={height-96}:color=#E5B84B@0.5:t=2,"
      f"drawtext=text='{safe_label}'{font_arg}:fontcolor=#F5F7FA"
      f":fontsize={46 if height > width else 42}:x=84:y={int(height*0.46)}"
  )
  cmd = [
      "ffmpeg",
      "-y",
      "-f",
      "lavfi",
      "-i",
      vf,
      "-frames:v",
      "1",
      card_path,
  ]
  subprocess.run(cmd, check=True)
  return card_path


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
  font_arg = f":fontfile={FONT_PATH}" if os.path.exists(FONT_PATH) else ""

  media_path = media_info.get("path") if media_info else None
  media_kind = media_info.get("kind") if media_info else None

  if not media_path or not os.path.exists(media_path):
    media_path = _fallback_card(
        os.path.join(os.path.dirname(out_scene_path), f"fb_{scene_index}.png"),
        width,
        height,
        on_screen_text or f"BÖLÜM {scene_index}",
    )
    media_kind = "image"

  # Görsel veya video girişini hazırla
  if media_kind == "video":
    in_args = ["-stream_loop", "-1", "-i", media_path]
    base_visual = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},trim=duration={dur:.3f},setpts=PTS-STARTPTS,"
        f"drawbox=x=0:y=0:w={width}:h={height}:color=#0A0D12@0.28:t=fill[vbg]"
    )
  else:
    # Görseli çözünürlüğe oturt ve hafif sinematik yakınlaştırma uygula
    frames = max(25, int(round(dur * 25)))
    in_args = ["-loop", "1", "-i", media_path]
    base_visual = (
        f"[0:v]scale={width*2}:{height*2}:force_original_aspect_ratio=increase,"
        f"crop={width*2}:{height*2},"
        f"zoompan=z='min(zoom+0.0006,1.12)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps=25,"
        f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,"
        f"drawbox=x=0:y=0:w={width}:h={height}:color=#0A0D12@0.25:t=fill[vbg]"
    )

  # Üst bilgi şeridi (kısa başlık/vurgu)
  overlay_text = _escape_drawtext(on_screen_text)[:60]
  if overlay_text:
    banner_y = 64 if is_vertical else 44
    banner_h = 64 if is_vertical else 52
    font_sz = 32 if is_vertical else 26
    styled_visual = (
        f"{base_visual};"
        f"[vbg]drawbox=x=48:y={banner_y}:w={width-96}:h={banner_h}:color=#0A0D12@0.72:t=fill,"
        f"drawbox=x=48:y={banner_y}:w=6:h={banner_h}:color=#E5B84B:t=fill,"
        f"drawtext=text='{overlay_text}'{font_arg}:fontcolor=#F5F7FA:fontsize={font_sz}:x=70:y={banner_y+12}[vbanner]"
    )
    last_v = "[vbanner]"
  else:
    styled_visual = f"{base_visual};[vbg]null[vbanner]"
    last_v = "[vbanner]"

  # Altyazı (SRT) ekle
  if srt_path and os.path.exists(srt_path):
    esc_srt = _escape_subtitle_path(srt_path)
    sub_fontsize = 22 if is_vertical else 18
    margin_v = 140 if is_vertical else 48
    force_style = (
        f"FontName=Noto Sans,FontSize={sub_fontsize},"
        f"PrimaryColour=&H00FAF7F5,BackColour=&H800A0D12,"
        f"BorderStyle=3,Outline=1,Shadow=0,MarginV={margin_v}"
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
      "22",
      "-pix_fmt",
      "yuv420p",
      "-c:a",
      "aac",
      "-b:a",
      "128k",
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
  if not music_path or not os.path.exists(music_path):
    return video_path

  total_dur = probe_media_duration(video_path)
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
  """
    scenes_data içindeki her öğe:
      {"media_info": dict|None, "audio_path": str, "srt_path": str, "duration": float, "on_screen_text": str}
    """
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

  if music_path and os.path.exists(music_path):
    _mix_background_music(raw_merged, music_path, output_mp4, music_volume)
  else:
    os.makedirs(os.path.dirname(output_mp4), exist_ok=True)
    subprocess.run(["cp", raw_merged, output_mp4], check=True)

  total_duration = probe_media_duration(output_mp4)
  return output_mp4, total_duration
