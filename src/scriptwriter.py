import json
import os
import re
import time
from google import genai


def _extract_json(raw_text: str) -> dict:
  cleaned = raw_text.strip()
  cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
  cleaned = re.sub(r"\s*```$", "", cleaned)
  return json.loads(cleaned)


def _generate_with_retry(client, model_name: str, contents: list, max_attempts: int = 4):
  last_exc = None
  for attempt in range(max_attempts):
    try:
      return client.models.generate_content(
          model=model_name,
          contents=contents,
      )
    except Exception as exc:
      last_exc = exc
      err_str = str(exc)
      is_transient = any(
          code in err_str
          for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "500")
      )
      if is_transient and attempt < max_attempts - 1:
        wait_sec = 5 * (attempt + 1)
        print(f"Gemini geçici yoğunluk ({attempt + 1}/{max_attempts}), {wait_sec}s bekleniyor...")
        time.sleep(wait_sec)
        continue
      raise
  raise last_exc


def generate_scripts(
    research_data: dict,
    prompt_path: str = "prompts/script.txt",
    model_name: str = "gemini-3.5-flash-lite",
) -> dict:
  api_key = os.environ.get("GEMINI_API_KEY", "").strip()
  if not api_key:
    raise RuntimeError("GEMINI_API_KEY ortam değişkeni tanımlı değil.")

  with open(prompt_path, "r", encoding="utf-8") as f:
    system_prompt = f.read()

  user_message = (
      "Aşağıdaki doğrulanmış araştırma dosyasını kullanarak PERDE ARKASI"
      " kanalı için uzun belgesel senaryosu, 3 bağımsız Shorts senaryosu ve SEO"
      " paketini JSON formatında üret:\n\n"
      f"{json.dumps(research_data, ensure_ascii=False, indent=2)}"
  )

  client = genai.Client(api_key=api_key)
  response = _generate_with_retry(
      client=client,
      model_name=model_name,
      contents=[system_prompt, user_message],
  )

  if not response.text:
    raise RuntimeError("Gemini senaryo yanıtı boş döndü.")

  script_bundle = _extract_json(response.text)

  long_scenes = script_bundle.get("long_video", {}).get("scenes", [])
  shorts_list = script_bundle.get("shorts", [])

  if len(long_scenes) < 6:
    raise ValueError(
        f"Uzun belgesel sahne sayısı yetersiz ({len(long_scenes)}). En az 6"
        " bölüm bekleniyor."
    )
  if len(shorts_list) < 2:
    raise ValueError(
        f"Üretilen Shorts sayısı yetersiz ({len(shorts_list)}). En az 2-3"
        " bağımsız Shorts bekleniyor."
    )

  return script_bundle
