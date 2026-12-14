import json
import os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def get_youtube_service():
  token_raw = os.environ.get("YT_TOKEN_JSON")
  if not token_raw:
    raise RuntimeError("YT_TOKEN_JSON secret bulunamadi.")

  token_data = json.loads(token_raw)
  creds = Credentials.from_authorized_user_info(token_data, SCOPES)

  if creds and creds.expired and creds.refresh_token:
    creds.refresh(Request())

  return build("youtube", "v3", credentials=creds)


def upload_video(
    video_path, title, description, tags=None, privacy_status="private"
):
  youtube = get_youtube_service()

  body = {
      "snippet": {
          "title": title[:100],
          "description": description,
          "tags": tags or ["perde arkasında", "iş dünyası", "mühendislik"],
          "categoryId": "27",
          "defaultLanguage": "tr",
          "defaultAudioLanguage": "tr",
      },
      "status": {
          "privacyStatus": privacy_status,
          "selfDeclaredMadeForKids": False,
      },
  }

  media = MediaFileUpload(video_path, chunksize=-1, resumable=True)
  request = youtube.videos().insert(
      part="snippet,status", body=body, media_body=media
  )

  response = None
  while response is None:
    _, response = request.next_chunk()

  return response.get("id")
