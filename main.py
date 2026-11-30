import os
import requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

IG_USER_ID = os.environ["IG_USER_ID"]
IG_ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"]
YT_CLIENT_ID = os.environ["YT_CLIENT_ID"]
YT_CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"]
YT_REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"]

HISTORY_FILE = "uploaded_ids.txt"


def get_uploaded_ids():
    if not os.path.exists(HISTORY_FILE):
        return set()
    with open(HISTORY_FILE, "r") as f:
        return set(line.strip() for line in f if line.strip())


def save_uploaded_id(media_id):
    with open(HISTORY_FILE, "a") as f:
        f.write(f"{media_id}\n")


def get_instagram_reels():
    url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media"
    params = {
        "fields": "id,caption,media_type,media_product_type,media_url,timestamp",
        "access_token": IG_ACCESS_TOKEN,
        "limit": 10,
    }
    resp = requests.get(url, params=params)
    resp.raise_for_status()
    data = resp.json().get("data", [])
    return [
        item for item in data
        if item.get("media_product_type") == "REELS" and item.get("media_url")
    ]


def get_youtube_client():
    creds = Credentials(
        token=None,
        refresh_token=YT_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET,
    )
    return build("youtube", "v3", credentials=creds)


def upload_to_youtube(youtube, video_path, caption):
    clean_caption = caption or "New Short"
    title = f"{clean_caption[:85].strip()} #Shorts"
    description = f"{clean_caption}\n\n#Shorts"

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    return response["id"]


def main():
    uploaded_ids = get_uploaded_ids()
    reels = get_instagram_reels()

    new_reels = [r for r in reversed(reels) if r["id"] not in uploaded_ids]

    if not new_reels:
        print("No new Reels to upload.")
        return

    youtube = get_youtube_client()

    for reel in new_reels:
        media_id = reel["id"]
        video_url = reel["media_url"]
        caption = reel.get("caption", "")
        temp_file = f"{media_id}.mp4"

        print(f"Downloading Reel {media_id}...")
        r = requests.get(video_url, stream=True)
        r.raise_for_status()
        with open(temp_file, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)

        try:
            print(f"Uploading {media_id} to YouTube Shorts...")
            yt_id = upload_to_youtube(youtube, temp_file, caption)
            print(f"Successfully uploaded! YouTube Video ID: {yt_id}")
            save_uploaded_id(media_id)
        finally:
            if os.path.exists(temp_file):
                os.remove(temp_file)


if __name__ == "__main__":
    main()
