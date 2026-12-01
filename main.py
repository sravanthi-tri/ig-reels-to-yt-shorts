import os
import tempfile
from pathlib import Path
import yt_dlp
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

MAX_UPLOADS_PER_RUN = 5  # Stays safely within daily upload limits


def get_youtube_service():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    return build("youtube", "v3", credentials=creds)


def download_reel(url: str, out_dir: Path) -> tuple[Path, str]:
    ydl_opts = {
        "format": "mp4/bestvideo+bestaudio/best",
        "merge_output_format": "mp4",
        "outtmpl": str(out_dir / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
    }
    if Path("cookies.txt").exists():
        ydl_opts["cookiefile"] = "cookies.txt"

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        video_id = info.get("id", "reel")

        # Check the exact merged .mp4 path first, then fall back to any downloaded video in out_dir
        expected_mp4 = out_dir / f"{video_id}.mp4"
        if expected_mp4.exists():
            filename = expected_mp4
        else:
            files = [f for f in out_dir.iterdir() if f.is_file() and f.suffix != ".part"]
            if not files:
                raise FileNotFoundError(f"No downloaded video file found for {url}")
            filename = files[0]

        title = (info.get("title") or "Instagram Reel")[:95]
        if "#shorts" not in title.lower():
            title = f"{title} #shorts"[:100]
        return filename, title


def upload_short(youtube, video_path: Path, title: str):
    body = {
        "snippet": {
            "title": title,
            "description": "Uploaded automatically #shorts",
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": "private",
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    print(f"Uploaded '{title}' -> Video ID: {response.get('id')}")


def main():
    reels_file = Path("reels.txt")
    uploaded_file = Path("uploaded.txt")

    if not reels_file.exists():
        print("No reels.txt found.")
        return

    already_uploaded = set()
    if uploaded_file.exists():
        already_uploaded = {
            line.strip().split("?")[0]
            for line in uploaded_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }

    pending_urls = [
        line.strip().split("?")[0]
        for line in reels_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
        and not line.strip().startswith("#")
        and line.strip().split("?")[0] not in already_uploaded
    ]

    if not pending_urls:
        print("All Reels in reels.txt have already been uploaded.")
        return

    batch = pending_urls[:MAX_UPLOADS_PER_RUN]
    youtube = get_youtube_service()

    for url in batch:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            print(f"Processing: {url}")
            try:
                video_path, title = download_reel(url, tmp_path)
                upload_short(youtube, video_path, title)
                with uploaded_file.open("a", encoding="utf-8") as f:
                    f.write(url + "\n")
            except Exception as e:
                print(f"Skipping {url} due to error: {e}")


if __name__ == "__main__":
    main()
