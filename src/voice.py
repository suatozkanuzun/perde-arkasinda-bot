import asyncio
import os
import re
import time
import edge_tts
from src.media import probe_media_duration


def _format_srt_timestamp(seconds: float) -> str:
  total_ms = max(0, int(round(seconds * 1000)))
  hours = total_ms // 3_600_000
  rem = total_ms % 3_600_000
  minutes = rem // 60_000
  rem = rem % 60_000
  secs = rem // 1000
  millis = rem % 1000
  return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _split_for_subtitles(text: str, max_chars: int = 46) -> list[str]:
  """Uzun cümleleri ekranda rahat okunan kısa altyazı bloklarına böler."""
  sentences = re.split(r"(?<=[.!?…])\s+", text.strip())
  chunks: list[str] = []
  for sent in sentences:
    sent = sent.strip()
    if not sent:
      continue
    if len(sent) <= max_chars:
      chunks.append(sent)
      continue
    words = sent.split()
    current = ""
    for w in words:
      candidate = f"{current} {w}".strip()
      if len(candidate) <= max_chars:
        current = candidate
      else:
        if current:
          chunks.append(current)
        current = w
    if current:
      chunks.append(current)
  return chunks or [text.strip()]


def build_srt_for_scene(
    text: str, duration_sec: float, srt_path: str
) -> str:
  """Sahne süresine orantılı .srt altyazı dosyası üretir."""
  os.makedirs(os.path.dirname(srt_path), exist_ok=True)
  chunks = _split_for_subtitles(text)
  weights = [max(1, len(c)) for c in chunks]
  total_weight = sum(weights)

  cursor = 0.0
  lines: list[str] = []
  for idx, (chunk, weight) in enumerate(zip(chunks, weights), start=1):
    seg_dur = duration_sec * (weight / total_weight)
    start_ts = _format_srt_timestamp(cursor)
    end_ts = _format_srt_timestamp(cursor + seg_dur)
    lines.append(str(idx))
    lines.append(f"{start_ts} --> {end_ts}")
    lines.append(chunk)
    lines.append("")
    cursor += seg_dur

  with open(srt_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
  return srt_path


async def _synth_async(
    text: str,
    mp3_path: str,
    voice: str,
    rate: str,
    pitch: str,
) -> None:
  communicate = edge_tts.Communicate(
      text=text, voice=voice, rate=rate, pitch=pitch
  )
  await communicate.save(mp3_path)


def synthesize_narration(
    text: str,
    mp3_path: str,
    srt_path: str,
    voice: str = "tr-TR-AhmetNeural",
    rate: str = "+0%",
    pitch: str = "+0Hz",
) -> tuple[str, str, float]:
  """Türkçe seslendirme üretir, süresini ölçer ve .srt altyazı oluşturur."""
  os.makedirs(os.path.dirname(mp3_path), exist_ok=True)
  fallback_voices = [voice, voice, "tr-TR-EmelNeural", "tr-TR-AhmetNeural"]
  last_exc = None

  for attempt, v in enumerate(fallback_voices):
    try:
      asyncio.run(_synth_async(text, mp3_path, v, rate, pitch))
      if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 0:
        last_exc = None
        break
    except Exception as exc:
      last_exc = exc
      wait_sec = 3 * (attempt + 1)
      print(f"Edge TTS denemesi {attempt + 1} başarısız ({v}): {exc}. {wait_sec}s bekleniyor...")
      time.sleep(wait_sec)

  if last_exc is not None:
    try:
      from gtts import gTTS
      print("Edge TTS 403/bağlantı hatası sonrası gTTS yedeğine geçiliyor...")
      gTTS(text=text, lang="tr").save(mp3_path)
    except Exception as gtts_exc:
      raise RuntimeError(
          f"Seslendirme başarısız (Edge TTS: {last_exc}; gTTS: {gtts_exc})"
      ) from last_exc

  duration_sec = probe_media_duration(mp3_path)
  build_srt_for_scene(text, duration_sec, srt_path)
  return mp3_path, srt_path, duration_sec
