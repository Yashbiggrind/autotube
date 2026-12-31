import argparse, datetime, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from dotenv import load_dotenv
load_dotenv(os.path.join(ROOT, ".env"))

from youtube_auth import get_credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="")
    ap.add_argument("--spec", default=os.path.join(ROOT, "daily", "job_spec.json"))
    args = ap.parse_args()

    spec = json.load(open(args.spec, encoding="utf-8-sig")) if os.path.exists(args.spec) else {}
    vid = spec.get("id", "daily")
    video = args.video or os.path.join(ROOT, "output", f"{vid}_1080x1920.mp4")
    if not os.path.exists(video):
        raise SystemExit(f"Missing final video: {video}")

    title = spec.get("title", "Daily 3D Short")
    desc = spec.get("description", title + "\n\n#shorts #science #explained")
    privacy = os.getenv("PRIVACY_STATUS", "private").strip() or "private"

    creds = get_credentials(interactive=False)
    yt = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": title[:100],
            "description": desc[:5000],
            "tags": ["shorts", "science", "3d animation", "explained", "facts"],
            "categoryId": "28",
        },
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(video, mimetype="video/mp4", resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = req.next_chunk()
        if status:
            print(f"Upload {int(status.progress() * 100)}%", flush=True)

    yt_id = response["id"]
    url = f"https://youtube.com/watch?v={yt_id}"
    print(f"UPLOADED ({privacy}): {url}")

    hist_path = os.path.join(ROOT, "history.json")
    try:
        hist = json.load(open(hist_path, encoding="utf-8-sig")) if os.path.exists(hist_path) else []
    except Exception:
        hist = []
    hist.append({
        "date": datetime.date.today().isoformat(),
        "topic": spec.get("topic", title),
        "title": title,
        "video_id": yt_id,
        "url": url,
    })
    with open(hist_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(hist, f, indent=2, ensure_ascii=False)

if __name__ == "__main__":
    main()
