import sys
from pathlib import Path

# Add project root to path so we can import youtube_auth
sys.path.insert(0, str(Path(__file__).parent))

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from youtube_auth import get_credentials

def main():
    video_path = Path(sys.argv[1])
    title      = sys.argv[2] if len(sys.argv) > 2 else video_path.stem
    desc       = sys.argv[3] if len(sys.argv) > 3 else ""
    privacy    = sys.argv[4] if len(sys.argv) > 4 else "private"

    if not video_path.exists():
        print(f"ERROR: file not found: {video_path}", flush=True)
        sys.exit(1)

    print(f"[upload] file: {video_path}", flush=True)
    print(f"[upload] title: {title}", flush=True)
    print(f"[upload] privacy: {privacy}", flush=True)

    creds = get_credentials(interactive=False)
    yt = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": title[:100],
            "description": desc[:5000],
            "categoryId": "28",   # Science & Technology
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        chunksize=8 * 1024 * 1024,
        resumable=True,
    )

    request = yt.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            pct = int(status.progress() * 100)
            print(f"[upload] {pct}%", flush=True)

    vid = response["id"]
    print(f"[upload] DONE  https://youtube.com/watch?v={vid}", flush=True)
    print(f"[upload] studio: https://studio.youtube.com/video/{vid}/edit", flush=True)

if __name__ == "__main__":
    main()