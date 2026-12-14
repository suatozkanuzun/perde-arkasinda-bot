import os
import subprocess
import requests

WIKI_HEADERS = {
    "User-Agent": (
        "PerdeArkasiBot/1.0"
        " (https://github.com/perde-arkasinda-bot; contact@example.com)"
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


def fetch_pexels_media(
    query: str, dest_base_path: str, vertical: bool = False
) -> dict | None:
  """Pexels API üzerinden ücretsiz stok video veya görsel indirir."""
  api_key = os.environ.get("PEXELS_API_KEY", "").strip()
  if not api_key:
    return None

  headers = {"Authorization": api_key}
  orientation = "portrait" if vertical else "landscape"

  # Önce video ara
  video_url = "https://api.pexels.com/videos/search"
  try:
    resp = requests.get(
        video_url,
        headers=headers,
        params={
            "query": query,
            "orientation": orientation,
            "per_page": 5,
        },
        timeout=20,
    )
    if resp.status_code == 200:
      videos = resp.json().get("videos", [])
      for vid in videos:
        files = vid.get("video_files", [])
        # Kaliteli ama aşırı büyük olmayan mp4 dosyasını seç
        mp4_files = [
            vf
            for vf in files
            if vf.get("file_type") == "video/mp4" and vf.get("width", 0) >= 720
        ]
        mp4_files.sort(key=lambda x: abs(x.get("width", 0) - 1280))
        if mp4_files:
          dl_url = mp4_files[0].get("link", "")
          mp4_path = dest_base_path + ".mp4"
          if _download_file(dl_url, mp4_path):
            return {
                "path": mp4_path,
                "kind": "video",
                "source": "pexels_video",
                "query": query,
            }
  except requests.RequestException:
    pass

  # Video bulunamazsa fotoğraf ara
  photo_url = "https://api.pexels.com/v1/search"
  try:
    resp = requests.get(
        photo_url,
        headers=headers,
        params={
            "query": query,
            "orientation": orientation,
            "per_page": 5,
        },
        timeout=20,
    )
    if resp.status_code == 200:
      photos = resp.json().get("photos", [])
      for ph in photos:
        src_url = ph.get("src", {}).get("large2x") or ph.get("src", {}).get(
            "large"
        )
        if src_url:
          jpg_path = dest_base_path + ".jpg"
          if _download_file(src_url, jpg_path):
            return {
                "path": jpg_path,
                "kind": "image",
                "source": "pexels_photo",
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
  """Sahne için önce Wikimedia (tarihsel görsel), ardından Pexels dener."""
  if prefer_historical:
    wiki_res = fetch_wikimedia_image(query, dest_base_path)
    if wiki_res:
      return wiki_res

  pexels_res = fetch_pexels_media(query, dest_base_path, vertical=vertical)
  if pexels_res:
    return pexels_res

  if not prefer_historical:
    wiki_res = fetch_wikimedia_image(query, dest_base_path)
    if wiki_res:
      return wiki_res

  return None
