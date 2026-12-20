import asyncio
import os
import re
import subprocess
import time
from pathlib import Path

import edge_tts
import requests
from PIL import Image, ImageDraw, ImageFont

VOICE_TR = "tr-TR-AhmetNeural"
VOICE_RATE = "-2%"
VOICE_PITCH = "-3Hz"


def _clean_for_tts(text: str) -> str:
    s = (text or "").strip()
    replacements = [
        (r"\bMilyar\b", "milyar"),
        (r"\bMilyon\b", "milyon"),
        (r"\bCEO\b", "si i o"),
        (r"\bABD\b", "Amerika"),
        (r"\bTV\b", "televizyon"),
        (r"\$", " dolar "),
        (r"€", " euro "),
        (r"%", " yüzde "),
    ]
    for pat, rep in replacements:
        s = re.sub(pat, rep, s)
    return re.sub(r"\s+", " ", s).strip()


async def _edge_save(text: str, out_mp3: str) -> None:
    comm = edge_tts.Communicate(text, VOICE_TR, rate=VOICE_RATE, pitch=VOICE_PITCH)
    await comm.save(out_mp3)


def generate_tts(text: str, output_mp3: str) -> float:
    clean = _clean_for_tts(text)
    for attempt in range(3):
        try:
            asyncio.run(_edge_save(clean, output_mp3))
            if os.path.exists(output_mp3) and os.path.getsize(output_mp3) > 500:
                return get_duration(output_mp3)
        except Exception as exc:
            print(f"[TTS] edge-tts deneme {attempt + 1}/3 hata: {exc}")
            time.sleep(2 * (attempt + 1))

    # Fallback: gTTS
    from gtts import gTTS
    gTTS(clean, lang="tr").save(output_mp3)
    return get_duration(output_mp3)


def get_duration(path: str) -> float:
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(probe.stdout.strip())


def fetch_pixabay_broll(query: str, out_mp4: str, is_shorts: bool) -> str | None:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return None
    queries = [query, "corporate office night", "city skyscraper lights", "business finance screen"]
    for q in [x for x in queries if x]:
        try:
            r = requests.get(
                "https://pixabay.com/api/videos/",
                params={"key": api_key, "q": q, "per_page": 6, "safesearch": "true"},
                timeout=15,
            )
            hits = r.json().get("hits") or []
            for hit in hits:
                vids = hit.get("videos") or {}
                choice = vids.get("medium") or vids.get("large") or vids.get("small")
                if not choice or not choice.get("url"):
                    continue
                if is_shorts and choice.get("height", 0) < choice.get("width", 0):
                    # Dikey için bulamazsa yine crop edilip kullanılabilir
                    pass
                vr = requests.get(choice["url"], timeout=30)
                if vr.status_code == 200 and len(vr.content) > 50_000:
                    Path(out_mp4).write_bytes(vr.content)
                    return out_mp4
        except Exception as exc:
            print(f"[Pixabay] '{q}' hata: {exc}")
    return None


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def create_badge_png(badge_text: str, out_png: str, width: int, height: int, is_shorts: bool) -> str:
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    txt = (badge_text or "PERDE ARKASINDA").upper().strip()[:28]
    font_size = 42 if is_shorts else 30
    font = _load_font(font_size)
    bbox = draw.textbbox((0, 0), txt, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]

    pad_x, pad_y = 28, 16
    x = 56 if not is_shorts else (width - (tw + pad_x * 2)) // 2
    y = 48 if not is_shorts else 120
    box = [x, y, x + tw + pad_x * 2, y + th + pad_y * 2]

    draw.rounded_rectangle(box, radius=14, fill=(10, 18, 36, 210), outline=(212, 175, 55, 255), width=3)
    draw.text((x + pad_x, y + pad_y - 2), txt, font=font, fill=(245, 232, 180, 255))
    img.save(out_png)
    return out_png


def create_fallback_card(out_png: str, title: str, width: int, height: int) -> str:
    img = Image.new("RGB", (width, height), (12, 18, 32))
    draw = ImageDraw.Draw(img)
    draw.rectangle([48, 48, width - 48, height - 48], outline=(212, 175, 55), width=3)
    font_brand = _load_font(54 if width >= height else 62)
    font_sub = _load_font(30 if width >= height else 38)
    b1 = draw.textbbox((0, 0), "PERDE ARKASINDA", font=font_brand)
    draw.text(((width - (b1[2] - b1[0])) // 2, height // 2 - 50), "PERDE ARKASINDA", font=font_brand, fill=(245, 245, 245))
    short_title = (title or "")[:36]
    b2 = draw.textbbox((0, 0), short_title, font=font_sub)
    draw.text(((width - (b2[2] - b2[0])) // 2, height // 2 + 28), short_title, font=font_sub, fill=(212, 175, 55))
    img.save(out_png)
    return out_png


def _ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_exact_ass(scene_texts: list[str], scene_durs: list[float], out_ass: str, width: int, height: int, is_shorts: bool) -> str:
    font_size = 58 if is_shorts else 40
    margin_v = 260 if is_shorts else 72
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{font_size},&H00FFFFFF,&H0000D4FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,2,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    t = 0.0
    max_words = 4 if is_shorts else 8
    for text, dur in zip(scene_texts, scene_durs):
        words = (text or "").split()
        if not words:
            t += dur
            continue
        chunks = [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]
        total_chars = sum(len(c) for c in chunks) or 1
        cur = t
        for ch in chunks:
            seg_d = dur * (len(ch) / total_chars)
            safe = ch.replace("{", "").replace("}", "")
            lines.append(f"Dialogue: 0,{_ass_time(cur)},{_ass_time(cur + seg_d)},Default,,0,0,0,,{safe}")
            cur += seg_d
        t += dur

    Path(out_ass).write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return out_ass


def build_scene_clip(media_path: str, mp3_path: str, badge_png: str, duration: float, width: int, height: int, out_mp4: str, is_video: bool) -> None:
    if is_video:
        in_args = ["-stream_loop", "-1", "-i", media_path]
        v_filter = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps=30,format=yuv420p[bg];"
            f"[bg][1:v]overlay=0:0[v]"
        )
    else:
        frames = max(int(duration * 30), 30)
        in_args = ["-loop", "1", "-i", media_path]
        v_filter = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},"
            f"zoompan=z='min(zoom+0.0007,1.12)':d={frames}:s={width}x{height}:fps=30,"
            f"setsar=1,format=yuv420p[bg];"
            f"[bg][1:v]overlay=0:0[v]"
        )

    cmd = [
        "ffmpeg", "-y",
        *in_args,
        "-i", badge_png,
        "-i", mp3_path,
        "-filter_complex", v_filter,
        "-map", "[v]",
        "-map", "2:a",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "128k",
        out_mp4,
    ]
    subprocess.run(cmd, check=True)


def concat_and_subtitle(clip_files: list[str], scene_texts: list[str], scene_durs: list[float], output_mp4: str, width: int, height: int, is_shorts: bool) -> str:
    os.makedirs(os.path.dirname(output_mp4) or ".", exist_ok=True)
    temp_dir = "output/temp_scenes"
    os.makedirs(temp_dir, exist_ok=True)

    list_txt = os.path.join(temp_dir, "clips_concat.txt")
    with open(list_txt, "w", encoding="utf-8") as f:
        for c in clip_files:
            f.write(f"file '{os.path.abspath(c)}'\n")

    merged = os.path.join(temp_dir, "merged_raw.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_txt, "-c", "copy", merged],
        check=True,
    )

    ass_path = os.path.join(temp_dir, "subs.ass")
    build_exact_ass(scene_texts, scene_durs, ass_path, width, height, is_shorts=is_shorts)
    ass_escaped = ass_path.replace("\\", "/").replace(":", "\\:")

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", merged,
            "-vf", f"ass='{ass_escaped}'",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            "-movflags", "+faststart",
            output_mp4,
        ],
        check=True,
    )
    return output_mp4
