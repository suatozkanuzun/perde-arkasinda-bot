import os
import subprocess
import requests

WIKI_HEADERS = {
    "User-Agent": (
        "PerdeArkasiBot/1.0"
        " (https://github.com/suatozkanuzun; documentary-bot)"
    )
}


def probe_media_duration(file_path: str) -> float:
  """ffprobe ile video veya ses dosyasının süresini saniye olarak döndürür."""
  cmd = [
      "ffprobe",
      "-v",
      "error",
      "-show_entries",
      "format=duration",
      "-of",
      "default=noprint_wrappers=1:nokey=1",
      file_path,
  ]
  res = subprocess.run(cmd, capture_output=True, text=True, check=True)
  return float(res.stdout.strip())


def _download_file(url: str, dest_path: str, headers: dict | None = None) -> bool:
  try:
    resp = requests.get(
        url, headers=headers or {}, timeout=30, stream=True
    )
    if resp.status_code != 200:
      return False
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    with open(dest_path, "wb") as f:
      for chunk in resp.iter_content(chunk_size=65536):
        if chunk:
          f.write(chunk)
    return os.path.exists(dest_path) and os.path.getsize(dest_path) > 5000
  except requests.RequestException:
    return False


def fetch_wikimedia_image(query: str, dest_path: str) -> dict | None:
  """Wikimedia Commons üzerinden telif/lisans uyumlu gerçek görsel arar ve indirir."""
  api_url = "https://commons.wikimedia.org/w/api.php"
  params = {
      "action": "query",
      "generator": "search",
      "gsrsearch": f"{query} filetype:bitmap",
      "gsrnamespace": 6,
      "gsrlimit": 5,
      "prop": "imageinfo",
      "iiprop": "url|size|mime|extmetadata",
      "format": "json",
  }
  try:
    resp = requests.get(
        api_url, params=params, headers=WIKI_HEADERS, timeout=20
    )
    if resp.status_code != 200:
      return None
    pages = resp.json().get("query", {}).get("pages", {})
    for page in pages.values():
      infos = page.get("imageinfo", [])
      if not infos:
        continue
      info = infos[0]
      mime = info.get("mime", "")
      width = info.get("width", 0)
      height = info.get("height", 0)
      url = info.get("url", "")
      if mime not in ("image/jpeg", "image/png"):
        continue
      if width < 600 or height < 400 or not url:
        continue
      ext = ".jpg" if mime == "image/jpeg" else ".png"
      final_path = os.path.splitext(dest_path)[0] + ext
      if _download_file(url, final_path, headers=WIKI_HEADERS):
        return {
            "path": final_path,
            "kind": "image",
            "source": "wikimedia_commons",
            "query": query,
            "width": width,
            "height": height,
        }
  except requests.RequestException:
    return None
  return None


def fetch_pixabay_media(
    query: str, dest_base_path: str, vertical: bool = False
) -> dict | None:
  """Pixabay API üzerinden ücretsiz HD stok video veya fotoğraf indirir."""
  api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
  if not api_key or not query:
    return None

  # Önce HD video ara
  try:
    resp = requests.get(
        "https://pixabay.com/api/videos/",
        headers=WIKI_HEADERS,
        params={"key": api_key, "q": query, "safesearch": "true", "per_page": 5},
        timeout=20,
    )
    if resp.status_code == 200:
      for hit in resp.json().get("hits", []):
        vids = hit.get("videos", {})
        for tier in ("large", "medium", "small"):
          dl_url = vids.get(tier, {}).get("url")
          if dl_url:
            mp4_path = dest_base_path + ".mp4"
            if _download_file(dl_url, mp4_path, headers=WIKI_HEADERS):
              return {
                  "path": mp4_path,
                  "kind": "video",
                  "source": "pixabay_video",
                  "query": query,
              }
  except requests.RequestException:
    pass

  # Video bulunamazsa fotoğraf ara
  try:
    resp = requests.get(
        "https://pixabay.com/api/",
        headers=WIKI_HEADERS,
        params={
            "key": api_key,
            "q": query,
            "image_type": "photo",
            "orientation": "vertical" if vertical else "horizontal",
            "safesearch": "true",
            "per_page": 5,
        },
        timeout=20,
    )
    if resp.status_code == 200:
      for hit in resp.json().get("hits", []):
        src_url = hit.get("largeImageURL") or hit.get("webformatURL")
        if src_url:
          jpg_path = dest_base_path + ".jpg"
          if _download_file(src_url, jpg_path, headers=WIKI_HEADERS):
            return {
                "path": jpg_path,
                "kind": "image",
                "source": "pixabay_photo",
                "query": query,
            }
  except requests.RequestException:
    pass

  return None


def resolve_scene_media(
    query: str,
    dest_base_path: str,
    vertical: bool = False,
    prefer_historical: bool = True,
) -> dict | None:
  """Sahne için Pixabay HD video/fotoğraf ve Wikimedia dener; boş kalırsa genel iş dünyası videosu çeker."""
  if prefer_historical:
    wiki_res = fetch_wikimedia_image(query, dest_base_path)
    if wiki_res:
      return wiki_res

  pix_res = fetch_pixabay_media(query, dest_base_path, vertical=vertical)
  if pix_res:
    return pix_res

  if not prefer_historical:
    wiki_res = fetch_wikimedia_image(query, dest_base_path)
    if wiki_res:
      return wiki_res

  for fallback_q in ("corporate office city", "business finance technology", "city skyline night"):
    fb = fetch_pixabay_media(fallback_q, dest_base_path, vertical=vertical)
    if fb:
      return fb

  return None
