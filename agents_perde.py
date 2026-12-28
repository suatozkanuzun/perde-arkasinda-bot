import json
import os
import re
import time
from google import genai

MODEL_NAME = "gemini-3.5-flash-lite"
GEMINI_FALLBACK_MODELS = [
    MODEL_NAME,
    "gemini-3.1-flash-lite",
    "gemini-3.6-flash",
]
_DISCOVERED_MODELS_CACHE: list[str] | None = None


def _discover_live_flash_models(client) -> list[str]:
    global _DISCOVERED_MODELS_CACHE
    if _DISCOVERED_MODELS_CACHE is not None:
        return _DISCOVERED_MODELS_CACHE
    skip_words = ("image", "tts", "audio", "live", "embedding", "imagen", "veo", "robotics", "thinking")
    found: list[str] = []
    try:
        for m in client.models.list():
            name = (getattr(m, "name", "") or "").replace("models/", "").strip()
            low = name.lower()
            if not low.startswith("gemini-") or "flash" not in low:
                continue
            if any(b in low for b in skip_words):
                continue
            methods = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
            if methods and not any("generate" in str(a).lower() for a in methods):
                continue
            found.append(name)
        found = sorted(
            dict.fromkeys(found),
            key=lambda s: ("preview" not in s.lower(), "lite" in s.lower(), s),
            reverse=True,
        )
        _DISCOVERED_MODELS_CACHE = found[:6]
        if _DISCOVERED_MODELS_CACHE:
            print(f"[Gemini] Otomatik bulunan aktif modeller: {', '.join(_DISCOVERED_MODELS_CACHE)}")
    except Exception as exc:
        print(f"[Gemini] Model listesi alınamadı, sabit liste kullanılacak: {exc}")
        _DISCOVERED_MODELS_CACHE = []
    return _DISCOVERED_MODELS_CACHE


def _extract_json(text: str):
    raw = (text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        m = re.search(r"(\{.*\}|\[.*\])", raw, flags=re.S)
        if m:
            return json.loads(m.group(1))
        raise


def generate_script_json(prompt: str):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY bulunamadı.")
    client = genai.Client(api_key=api_key)
    last_err = None
    candidates = list(GEMINI_FALLBACK_MODELS)
    for attempt in range(4):
        for model_name in list(candidates):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config={"response_mime_type": "application/json", "temperature": 0.75},
                )
                return _extract_json(resp.text)
            except Exception as exc:
                last_err = exc
                msg = str(exc)
                if any(k in msg for k in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "overloaded", "500")):
                    print(f"[Gemini] {model_name} geçici yoğun (deneme {attempt + 1}/4), yedek deneniyor...")
                    continue
                if "404" in msg or "NOT_FOUND" in msg:
                    print(f"[Gemini] {model_name} artık aktif değil, listeden çıkarılıyor...")
                    if model_name in candidates:
                        candidates.remove(model_name)
                    for live_m in _discover_live_flash_models(client):
                        if live_m not in candidates:
                            candidates.append(live_m)
                    continue
                wait = 3 * (attempt + 1)
                print(f"[Gemini] Deneme {attempt + 1}/4 hata: {exc} ({wait}s bekleniyor)")
                time.sleep(wait)
        for live_m in _discover_live_flash_models(client):
            if live_m not in candidates:
                candidates.append(live_m)
        wait = 5 * (attempt + 1)
        print(f"[Gemini] Tüm modeller yoğun, {wait}s beklenip tekrar denenecek...")
        time.sleep(wait)
    raise RuntimeError(f"Gemini 4 denemede de yanıt vermedi: {last_err}")


def _as_dict(data) -> dict:
    if isinstance(data, dict):
        return data
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return {"scenes": data} if "narration" in data[0] else data[0]
    return {}


def _as_scenes(data, fallback: list[dict] | None = None) -> list[dict]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        scenes = data.get("scenes")
        if isinstance(scenes, list):
            return scenes
    return fallback or []


def hook_and_title_agent(topic_title: str, is_shorts: bool) -> dict:
    fmt = "35-48 saniyelik Türkçe YouTube Shorts" if is_shorts else "8-10 dakikalık Türkçe iş dünyası ve şirket çöküşü belgeseli"
    prompt = f"""
Sen Ajan 1: PERDE ARKASINDA YouTube kanalı için Kanca ve CTR Stratejistisin (şirket batışları, dev karar hataları, ekonomi ve strateji belgeselleri).
Konu: "{topic_title}"
Format: {fmt}

Görevler:
1. Merak uyandıran, net, belgesel tadında ve ucuz clickbait içermeyen 5 Türkçe başlık üret. Shorts için max 55 karakter + #Shorts. Uzun video için 50-65 karakter.
2. İlk 0-3 saniye için izleyicinin kaydırmasını durduracak 3 farklı açılış kancası yaz (çarpıcı rakam, gizli kırılma anı veya şok karar).
3. En güçlü başlık ve kanca çiftini seç.

Sadece TEK bir JSON nesnesi döndür:
- "winning_title": string
- "winning_hook": string
- "reason": 1 cümlelik seçim nedeni
"""
    data = _as_dict(generate_script_json(prompt))
    return {
        "winning_title": data.get("winning_title") or (f"{topic_title} #Shorts" if is_shorts else topic_title),
        "winning_hook": data.get("winning_hook") or "",
        "reason": data.get("reason") or "",
    }


def writer_agent(topic_title: str, winning_hook: str, is_shorts: bool) -> dict:
    if is_shorts:
        length_rules = (
            "35-48 saniyelik (~100-115 kelimelik) akıcı, vurucu Türkçe YouTube Shorts senaryosu yaz.\n"
            "5 veya 6 kısa sahneye böl.\n"
            "Son sahnede izleyiciyi yoruma veya abone olmaya çeken tek cümlelik doğal kapanış ekle."
        )
    else:
        length_rules = (
            "8-10 dakikalık (~1.300 kelimelik) derin, belgesel tadında Türkçe senaryo yaz.\n"
            "12 ile 14 sahneye böl. Her sahne EN AZ 95-110 kelime olsun ki video kesinlikle 8 dakikanın üstünde kalsın.\n"
            "Akış: (1) Zirve dönemi ve güç, (2) Görünmeyen risk ve yönetim hatası, "
            "(3) Kırılma anı ve kriz, (4) Finansal sonuç ve bugüne kalan ders."
        )

    prompt = f"""
Sen Ajan 2: PERDE ARKASINDA kanalının Kıdemli Belgesel Yazarısın.
Konu: "{topic_title}"
Açılış Kancası (Sahne 1 mutlaka bununla başlamalı): "{winning_hook}"

{length_rules}

Kurallar:
- Doğal, ciddi, sürükleyici ve sade belgesel Türkçesi kullan.
- "Merhaba arkadaşlar", "Kanalıma hoş geldiniz", "Bugün sizlerle" gibi klişe girişler kesinlikle yasak.
- Seslendirmeye uygun ritmik, nefes aldıran cümleler kur.

Sadece TEK bir JSON nesnesi döndür:
- "scenes": [{{"narration": string}}]
"""
    raw = generate_script_json(prompt)
    return {"scenes": _as_scenes(raw)}


def critic_agent(topic_title: str, draft_scenes: list[dict], is_shorts: bool) -> dict:
    min_max = "5 ile 6" if is_shorts else "12 ile 14"
    extra = (
        "Sadece son sahneye kısa bir abone/yorum çağrısı ekle."
        if is_shorts
        else "Her sahnenin en az 90 kelime kaldığından emin ol (8+ dk hedefi için kısaltma!). Ortada tek cümlelik doğal bir abone çağrısı ekleyebilirsin."
    )
    prompt = f"""
Sen Ajan 3: PERDE ARKASINDA için Retention (İzlenme Süresi) Denetçisisin.
Konu: "{topic_title}"

Aşağıdaki taslağı incele ve güçlendir:
{draft_scenes}

Kurallar:
1. Sıkıcı geçişleri, tekrarları ve yapay zeka kokan kalıpları temizle.
2. İlk 3 saniyeyi daha vurucu ve merak uyandırıcı yap.
3. {extra}
4. Sahne sayısını {min_max} arasında tut.

Sadece TEK bir JSON nesnesi döndür:
- "scenes": iyileştirilmiş [{{"narration": string}}]
- "edits_made": 1 kısa Türkçe özet cümle
"""
    raw = generate_script_json(prompt)
    data = _as_dict(raw)
    return {"scenes": _as_scenes(raw, fallback=draft_scenes), "edits_made": data.get("edits_made") or ""}


def director_and_growth_agent(topic_title: str, winning_title: str, scenes: list[dict], is_shorts: bool) -> dict:
    tags_hint = "6-8 Türkçe ekonomi/iş dünyası etiketi" if is_shorts else "10-12 Türkçe ekonomi/iş dünyası etiketi"
    desc_hint = (
        "2 vurucu Türkçe cümle + #perdearkasında #ekonomi #shorts"
        if is_shorts
        else "2 kısa Türkçe paragraf (şirket özeti + çıkarılacak ders) + temiz hashtagler"
    )
    thumb_hint = "başlıktan farklı, max 3 büyük harfli Türkçe kelime (ör. '32 MİLYAR $')" if not is_shorts else ""
    prompt = f"""
Sen Ajan 4: PERDE ARKASINDA için Görsel Yönetmen ve YouTube Büyüme Uzmanısın.
Konu: "{topic_title}"
Başlık: "{winning_title}"
Son Sahneler:
{scenes}

HER sahne için (aynı sıra ve sayıda) şunları ata:
- "narration": seslendirme metnini aynen koru
- "video_query": 2-3 kelimelik somut İNGİLİZCE Pixabay video arama kelimesi (marka adı yok, ör. "corporate office night", "stock market screen", "city skyscraper rain", "empty factory floor", "business meeting dark")
- "badge": 2-4 kelimelik büyük harf Türkçe bilgi kartı (ör. "1998 • ZİRVE", "KAYIP: 32 MİLYAR $")

Ayrıca büyüme paketini üret:
- "description": {desc_hint}
- "tags": {tags_hint} listesi
- "thumbnail_text": {thumb_hint}
- "pinned_comment": izleyiciyi yoruma çekecek tek net soru

Sadece TEK bir JSON nesnesi döndür:
"scenes", "description", "tags", "thumbnail_text", "pinned_comment".
"""
    raw = generate_script_json(prompt)
    data = _as_dict(raw)
    return {
        "scenes": _as_scenes(raw, fallback=scenes),
        "description": data.get("description") or f"{topic_title} #perdearkasında #ekonomi",
        "tags": data.get("tags") or ["perde arkasında", "ekonomi", "iş dünyası", "şirket hikayeleri", "belgesel"],
        "thumbnail_text": data.get("thumbnail_text") or "",
        "pinned_comment": data.get("pinned_comment") or "",
    }


def run_perde_agents(topic_title: str, is_shorts: bool) -> dict:
    print(f"[Agent 1] Kanca ve CTR analizi: {topic_title}")
    hook_pack = hook_and_title_agent(topic_title, is_shorts=is_shorts)
    print(f"[Agent 1] Seçilen başlık: {hook_pack['winning_title']}")

    print("[Agent 2] Belgesel yazarı senaryo oluşturuyor...")
    draft = writer_agent(topic_title, hook_pack["winning_hook"], is_shorts=is_shorts)
    draft_scenes = draft.get("scenes") or []
    if not draft_scenes:
        raise RuntimeError("Writer agent boş sahne döndürdü.")

    print("[Agent 3] Eleştirmen tempo ve 8+ dk kontrolü yapıyor...")
    edited = critic_agent(topic_title, draft_scenes, is_shorts=is_shorts)
    print(f"[Agent 3] Not: {edited['edits_made']}")

    print("[Agent 4] Görsel yönetmen ve büyüme paketi hazırlanıyor...")
    final_pack = director_and_growth_agent(
        topic_title,
        hook_pack["winning_title"],
        edited["scenes"],
        is_shorts=is_shorts,
    )

    return {
        "title": hook_pack["winning_title"],
        "description": final_pack["description"],
        "tags": final_pack["tags"],
        "thumbnail_text": final_pack["thumbnail_text"],
        "pinned_comment": final_pack["pinned_comment"],
        "scenes": final_pack["scenes"],
    }
