from datetime import datetime, timezone
import json
import os
import sys
import traceback

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
  sys.path.insert(0, ROOT_DIR)

from src.editor import assemble_video
from src.media import resolve_scene_media
from src.researcher import research_company
from src.scriptwriter import generate_scripts
from src.thumbnail import create_thumbnail
from src.voice import synthesize_narration
from src.youtube import upload_video


def _load_json(path: str, default):
  if not os.path.exists(path):
    return default
  with open(path, "r", encoding="utf-8") as f:
    return json.load(f)


def _save_json(path: str, data) -> None:
  os.makedirs(os.path.dirname(path), exist_ok=True)
  with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)


def _now_iso() -> str:
  return datetime.now(timezone.utc).isoformat()


def _pick_topic(topics: list[dict], topic_id: str | None = None) -> dict:
  if topic_id:
    for t in topics:
      if t.get("id") == topic_id:
        return t
    raise ValueError(f"Belirtilen topic_id bulunamadı: {topic_id}")

  for t in topics:
    if t.get("status") == "pending":
      return t

  raise RuntimeError(
      "İşlenecek 'pending' durumda yeni konu bulunamadı. config/topics.json"
      " içine yeni şirket ekleyin."
  )


def run_production(
    topic_id: str | None = None,
    privacy_status: str = "public",
) -> None:
  settings = _load_json(
      "config/settings.json",
      {
          "video": {
              "long_resolution": [1920, 1080],
              "shorts_resolution": [1080, 1920],
              "thumbnail_resolution": [1280, 720],
              "shorts_count_per_episode": 3,
          },
          "voice": {
              "tts_voice": "tr-TR-AhmetNeural",
              "rate": "+0%",
              "pitch": "+0Hz",
              "music_volume": 0.12,
          },
          "quotas": {"gemini_model": "gemini-3.5-flash-lite"},
      },
  )
  topics = _load_json("config/topics.json", [])
  topic = _pick_topic(topics, topic_id=topic_id)
  slug = topic["id"]
  out_dir = os.path.join("output", slug)
  os.makedirs(out_dir, exist_ok=True)

  try:
    topic["status"] = "in_progress"
    topic["created_at"] = _now_iso()
    topic["last_error"] = None
    _save_json("config/topics.json", topics)

    model_name = settings.get("quotas", {}).get(
        "gemini_model", "gemini-3.5-flash-lite"
    )
    voice_cfg = settings.get("voice", {})
    vid_cfg = settings.get("video", {})

    # 1) Araştırma
    research = research_company(topic, model_name=model_name)
    _save_json(os.path.join(out_dir, "research.json"), research)

    # 2) Senaryo (Uzun Belgesel + 3 Bağımsız Shorts + SEO)
    script_bundle = generate_scripts(research, model_name=model_name)
    _save_json(os.path.join(out_dir, "script.json"), script_bundle)

    seo = script_bundle.get("seo", {})
    titles = seo.get("title_alternatives", [])
    main_title = (
        titles[0]
        if titles
        else f"PERDE ARKASI: {topic['company']} Hikâyesi"
    )
    description = seo.get(
        "description",
        f"{topic['company']} belgeseli - PERDE ARKASI",
    )
    tags = seo.get(
        "tags",
        ["PERDE ARKASI", topic["company"], "ekonomi belgeseli", "iş dünyası"],
    )
    thumb_ideas = seo.get("thumbnail_ideas", [])
    hook_text = (
        thumb_ideas[0].get("hook_text", "BÜYÜK ÇÖKÜŞ")
        if thumb_ideas
        else "BÜYÜK ÇÖKÜŞ"
    )

    # 3) Uzun Video Sahne Hazırlığı (Ses + Altyazı + Görsel/Video)
    long_w, long_h = vid_cfg.get("long_resolution", [1920, 1080])
    long_scenes_raw = script_bundle.get("long_video", {}).get("scenes", [])
    long_work_dir = os.path.join(out_dir, "work_long")
    long_prepared = []
    first_image_path = None

    for idx, sc in enumerate(long_scenes_raw, start=1):
      narration = (sc.get("narration") or "").strip()
      if not narration:
        continue
      mp3_path = os.path.join(long_work_dir, f"s_{idx:02d}.mp3")
      srt_path = os.path.join(long_work_dir, f"s_{idx:02d}.srt")
      _, _, dur = synthesize_narration(
          text=narration,
          mp3_path=mp3_path,
          srt_path=srt_path,
          voice=voice_cfg.get("tts_voice", "tr-TR-AhmetNeural"),
          rate=voice_cfg.get("rate", "+0%"),
          pitch=voice_cfg.get("pitch", "+0Hz"),
      )

      query = sc.get("media_query") or f"{topic['company']} business history"
      media_base = os.path.join(long_work_dir, "media", f"m_{idx:02d}")
      media_info = resolve_scene_media(
          query=query,
          dest_base_path=media_base,
          vertical=False,
          prefer_historical=(idx <= 4),
      )
      if (
          first_image_path is None
          and media_info
          and media_info.get("kind") == "image"
      ):
        first_image_path = media_info.get("path")

      long_prepared.append({
          "media_info": media_info,
          "audio_path": mp3_path,
          "srt_path": srt_path,
          "duration": dur,
          "on_screen_text": sc.get("on_screen_text") or sc.get("chapter", ""),
      })

    long_mp4 = os.path.join(out_dir, "long_documentary.mp4")
    long_out, long_dur = assemble_video(
        scenes_data=long_prepared,
        output_mp4=long_mp4,
        width=long_w,
        height=long_h,
        work_dir=long_work_dir,
        music_path="assets/music/dark_documentary.mp3",
        music_volume=voice_cfg.get("music_volume", 0.12),
    )

    # 4) Kapak (Thumbnail) Üretimi
    th_w, th_h = vid_cfg.get("thumbnail_resolution", [1280, 720])
    thumb_path = os.path.join(out_dir, "thumbnail.jpg")
    create_thumbnail(
        output_path=thumb_path,
        hook_text=hook_text,
        company_name=topic["company"],
        bg_image_path=first_image_path,
        width=th_w,
        height=th_h,
    )

    # 5) Bağımsız Shorts Üretimi (3 adet)
    sh_w, sh_h = vid_cfg.get("shorts_resolution", [1080, 1920])
    max_shorts = int(vid_cfg.get("shorts_count_per_episode", 3))
    shorts_raw = script_bundle.get("shorts", [])[:max_shorts]
    generated_shorts = []

    for s_idx, sh in enumerate(shorts_raw, start=1):
      sh_work = os.path.join(out_dir, f"work_short_{s_idx}")
      sh_prepared = []
      for c_idx, sc in enumerate(sh.get("scenes", []), start=1):
        narration = (sc.get("narration") or "").strip()
        if not narration:
          continue
        mp3_p = os.path.join(sh_work, f"c_{c_idx:02d}.mp3")
        srt_p = os.path.join(sh_work, f"c_{c_idx:02d}.srt")
        _, _, dur = synthesize_narration(
            text=narration,
            mp3_path=mp3_p,
            srt_path=srt_p,
            voice=voice_cfg.get("tts_voice", "tr-TR-AhmetNeural"),
            rate=voice_cfg.get("rate", "+0%"),
            pitch=voice_cfg.get("pitch", "+0Hz"),
        )
        m_info = resolve_scene_media(
            query=sc.get("media_query") or f"{topic['company']} technology",
            dest_base_path=os.path.join(sh_work, "media", f"m_{c_idx:02d}"),
            vertical=True,
            prefer_historical=False,
        )
        sh_prepared.append({
            "media_info": m_info,
            "audio_path": mp3_p,
            "srt_path": srt_p,
            "duration": dur,
            "on_screen_text": sc.get("on_screen_text")
            or sh.get("hook_text", ""),
        })

      if sh_prepared:
        sh_out_path = os.path.join(out_dir, f"short_{s_idx}.mp4")
        assemble_video(
            scenes_data=sh_prepared,
            output_mp4=sh_out_path,
            width=sh_w,
            height=sh_h,
            work_dir=sh_work,
            music_path="assets/music/dark_documentary.mp3",
            music_volume=voice_cfg.get("music_volume", 0.12),
        )
        generated_shorts.append({
            "short_id": s_idx,
            "title": sh.get("title")
            or f"{topic['company']} - {sh.get('hook_text', 'Kısa Hikâye')} #Shorts",
            "file_path": sh_out_path,
        })

    # 6) Doğrudan YouTube'a Yükleme (Onaysız, varsayılan: public)
    long_yt_id = upload_video(
        video_path=long_out,
        title=main_title,
        description=description,
        tags=tags,
        thumbnail_path=thumb_path,
        privacy_status=privacy_status,
    )

    short_yt_ids = []
    for item in generated_shorts:
      s_id = upload_video(
          video_path=item["file_path"],
          title=item["title"],
          description=f"{description}\n\n#Shorts",
          tags=tags + ["Shorts"],
          thumbnail_path=None,
          privacy_status=privacy_status,
      )
      short_yt_ids.append(s_id)

    now_ts = _now_iso()
    topic["status"] = "published" if privacy_status == "public" else "uploaded"
    topic["published_at"] = now_ts
    topic["youtube_video_id"] = long_yt_id
    topic["shorts_video_ids"] = short_yt_ids
    _save_json("config/topics.json", topics)

    print(
        f"Yükleme tamamlandı ({privacy_status}). Uzun video: {long_out}"
        f" ({long_dur:.1f} sn), YT ID: {long_yt_id}, Shorts IDs: {short_yt_ids}"
    )

  except Exception as exc:
    topic["status"] = "failed"
    topic["last_error"] = f"{type(exc).__name__}: {exc}"
    _save_json("config/topics.json", topics)
    err_log = os.path.join(out_dir, "error.log")
    with open(err_log, "w", encoding="utf-8") as f:
      f.write(traceback.format_exc())
    raise


if __name__ == "__main__":
  t_id = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else None
  priv = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else "public"
  run_production(topic_id=t_id, privacy_status=priv)
