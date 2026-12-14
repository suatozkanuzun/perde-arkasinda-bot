import json
import os
import re
from google import genai
import requests

WIKI_HEADERS = {
    "User-Agent": (
        "PerdeArkasiBot/1.0"
        " (https://github.com/perde-arkasinda-bot; contact@example.com)"
    )
}


def fetch_wikipedia_context(company_name: str) -> str:
  """Ücretsiz Wikipedia API üzerinden doğrulanmış temel özet verisi çeker."""
  snippets = []
  for lang in ("tr", "en"):
    url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{requests.utils.quote(company_name)}"
    try:
      resp = requests.get(url, headers=WIKI_HEADERS, timeout=15)
      if resp.status_code == 200:
        data = resp.json()
        extract = data.get("extract", "").strip()
        if extract:
          snippets.append(f"[{lang.upper()} Wikipedia Özeti]: {extract}")
    except requests.RequestException:
      continue
  return "\n\n".join(snippets)


def _extract_json(raw_text: str) -> dict:
  cleaned = raw_text.strip()
  cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
  cleaned = re.sub(r"\s*```$", "", cleaned)
  return json.loads(cleaned)


def research_company(
    topic: dict,
    prompt_path: str = "prompts/research.txt",
    model_name: str = "gemini-3.5-flash-lite",
) -> dict:
  api_key = os.environ.get("GEMINI_API_KEY", "").strip()
  if not api_key:
    raise RuntimeError(
        "GEMINI_API_KEY ortam değişkeni tanımlı değil. Ücretsiz Gemini API"
        " anahtarını GitHub Secrets içine ekleyin."
    )

  with open(prompt_path, "r", encoding="utf-8") as f:
    system_prompt = f.read()

  wiki_context = fetch_wikipedia_context(topic["company"])

  user_message = (
      f"Şirket: {topic['company']}\n"
      f"Belgesel Açısı: {topic.get('angle', '')}\n\n"
      f"Doğrulanmış Ansiklopedik Referans Verileri:\n{wiki_context}\n\n"
      "Lütfen yukarıdaki referansları temel alarak belgesel araştırma dosyasını"
      " JSON formatında hazırla."
  )

  client = genai.Client(api_key=api_key)
  response = client.models.generate_content(
      model=model_name,
      contents=[system_prompt, user_message],
  )

  if not response.text:
    raise RuntimeError("Gemini araştırma yanıtı boş döndü.")

  research_data = _extract_json(response.text)
  research_data["source_context_present"] = bool(wiki_context)
  return research_data
