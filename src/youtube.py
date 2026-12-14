import json
import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]


def _load_credentials() -> Credentials:
  raw_json = os.environ.get("YT_TOKEN_JSON", "").strip()
  if raw_json:
    data = json.loads(raw_json)
    creds = Credentials.from_authorized_user_info(data, SCOPES)
  elif os.path.exists("token.json"):
    creds = Credentials.from_authorized_user_file("token.json", SCOPES)
  else:
    raise RuntimeError(
        "YT_TOKEN_JSON secret veya token.json bulunamadı. Lütfen GitHub Secrets"
        " içine YT_TOKEN_JSON ekleyin."
    )

  if creds.expired and creds.refresh_token:
    creds.refresh(Request())
  return creds


def get_youtube_client():
  creds = _load_credentials()
  return build("youtube", "v3", credentials=creds)


def upload_video_private(
    video_path: str,
    title: str,
    description: str,
    tags: list[str] | None = None,
    thumbnail_path: str | None = None,
    category_id: str = "27",  # 27 = Education / Documentary-style informational
) -> str:
  """Videoyu önce her zaman PRIVATE (Gizli) olarak yükler ve video_id döndürür."""
  if not os.path.exists(video_path):
    raise FileNotFoundError(f"Yüklenecek video bulunamadı: {video_path}")

  youtube = get_youtube_client()
  body = {
      "snippet": {
          "title": title[:100],
          "description": description[:4900],
          "tags": (tags or [])[:25],
          "categoryId": category_id,
          "defaultLanguage": "tr",
          "defaultAudioLanguage": "tr",
      },
      "status": {
          "privacyStatus": "private",
          "selfDeclaredMadeForKids": False,
      },
  }

  media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
  request = youtube.videos().insert(
      part="snippet,status",
      body=body,
      media_body=media,
  )

  response = None
  while response is None:
    _, response = request.next_chunk()

  video_id = response["id"]

  if thumbnail_path and os.path.exists(thumbnail_path):
    try:
      thumb_media = MediaFileUpload(
          thumbnail_path, mimetype="image/jpeg", resumable=False
      )
      youtube.thumbnails().set(
          videoId=video_id, media_body=thumb_media
      ).execute()
    except Exception:
      # Kanal thumbnail API doğrulaması henüz aktif değilse akışı kırma
      pass

  return video_id


def publish_video(
    video_id: str,
    new_title: str | None = None,
    privacy_status: str = "public",
) -> dict:
  """Yalnızca manuel onay sonrasında mevcut videonun durumunu ve başlığını günceller."""
  if privacy_status not in ("private", "unlisted", "public"):
    raise ValueError("Geçersiz privacy_status değeri.")

  youtube = get_youtube_client()
  existing = (
      youtube.videos()
      .list(part="snippet,status", id=video_id)
      .execute()
  )
  items = existing.get("items", [])
  if not items:
    raise RuntimeError(f"YouTube'da video bulunamadı: {video_id}")

  item = items[0]
  snippet = item["snippet"]
  if new_title and new_title.strip():
    snippet["title"] = new_title.strip()[:100]

  status = item["status"]
  status["privacyStatus"] = privacy_status

  updated = (
      youtube.videos()
      .update(
          part="snippet,status",
          body={
              "id": video_id,
              "snippet": snippet,
              "status": status,
          },
      )
      .execute()
  )
  return updated
