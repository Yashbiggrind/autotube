#!/usr/bin/env python3
"""Preflight check: python doctor.py

Tests every piece AutoTube needs, with real calls, and tells you exactly what to fix.
Costs nothing and uploads nothing.
"""
import asyncio
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).parent
results = []


def check(name, fn, fix=""):
    try:
        detail = fn()
        print(f"  OK    {name}" + (f"  ({detail})" if detail else ""))
        results.append(True)
    except Exception as ex:
        print(f"  FAIL  {name}: {str(ex)[:300]}")
        if fix:
            print(f"        -> {fix}")
        results.append(False)


def py_version():
    if sys.version_info < (3, 10):
        raise RuntimeError(f"Python {sys.version.split()[0]} is too old")
    return sys.version.split()[0]


def ffmpeg_ok():
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError(f"{tool} not found on PATH")
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    if " subtitles " not in out:
        raise RuntimeError("this FFmpeg build has no 'subtitles' filter (needs libass); install a full build")
    return subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0][:40]


def packages():
    missing = []
    for mod in ("requests", "feedparser", "edge_tts", "google.genai", "dotenv",
                "googleapiclient", "google_auth_oauthlib", "PIL", "numpy"):
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        raise RuntimeError("missing: " + ", ".join(missing))


def env_key(name):
    def f():
        if not os.getenv(name):
            raise RuntimeError(f"{name} is empty or missing in .env")
    return f


def gemini():
    from google import genai

    c = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    model = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
    r = c.models.generate_content(model=model, contents="Reply with the single word: ready")
    return f"{model} answered: {r.text.strip()[:20]}"


def pexels():
    import requests

    r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": os.environ["PEXELS_API_KEY"]},
                     params={"query": "technology", "orientation": "portrait", "per_page": 1}, timeout=30)
    if r.status_code == 401:
        raise RuntimeError("Pexels rejected the key (401)")
    r.raise_for_status()
    return f"{len(r.json().get('videos', []))} result(s)"


def edge_tts_ok():
    import edge_tts

    async def go():
        p = Path(tempfile.gettempdir()) / "autotube_doctor.mp3"
        await edge_tts.Communicate("Testing one two three.", os.getenv("TTS_VOICE", "en-US-AriaNeural")).save(str(p))
        return p.stat().st_size

    size = asyncio.run(go())
    if size < 1000:
        raise RuntimeError("got empty audio")
    return f"{size // 1024} KB of audio"


def trends():
    import feedparser
    import requests

    r = requests.get("https://news.google.com/rss/search?q=technology+when:1d&hl=en-US&gl=US&ceid=US:en",
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    n = len(feedparser.parse(r.content).entries)
    if n == 0:
        raise RuntimeError("Google News returned 0 items")
    return f"{n} headlines"


def image_provider():
    sys.path.insert(0, str(ROOT))
    import visuals

    return "works: " + visuals.test_image_provider()


def youtube_token():
    sys.path.insert(0, str(ROOT))
    from youtube_auth import get_credentials

    creds = get_credentials(interactive=False)
    if not creds.refresh_token:
        raise RuntimeError("token has no refresh_token; re-run youtube_auth.py")
    return "token valid and refreshable"


def main():
    print("AutoTube doctor\n")
    check("Python 3.10+", py_version, "install a newer Python from python.org")
    check("FFmpeg + subtitles filter", ffmpeg_ok, "Windows: winget install ffmpeg | macOS: brew install ffmpeg | Linux: apt install ffmpeg")
    check("Python packages", packages, "run: pip install -r requirements.txt")
    check("GEMINI_API_KEY set", env_key("GEMINI_API_KEY"), "get one free at https://aistudio.google.com/apikey and put it in .env")
    check("PEXELS_API_KEY set", env_key("PEXELS_API_KEY"), "get one free at https://www.pexels.com/api/ and put it in .env")
    if os.getenv("GEMINI_API_KEY"):
        check("Gemini responds", gemini, "set GEMINI_MODEL in .env to a model that shows a free tier in AI Studio")
    if os.getenv("PEXELS_API_KEY"):
        check("Pexels responds", pexels, "check the key, or wait if you hit the rate limit")
    check("edge-tts voice", edge_tts_ok, "cloud/VPN IPs are sometimes blocked; run on your own PC, or: pip install -U edge-tts")
    check("AI image provider", image_provider, "free provider may be busy or blocked; set IMAGE_PROVIDERS=gemini in .env, or the bot falls back to animated graphics")
    check("Trend sources (Google News)", trends, "check your internet connection")
    if os.getenv("YT_TOKEN_JSON") or (ROOT / "token.json").exists():
        check("YouTube login", youtube_token, "delete token.json and run: python youtube_auth.py")
    else:
        check("YouTube login", lambda: (_ for _ in ()).throw(RuntimeError("token.json not found")),
              "put client_secret.json here, then run: python youtube_auth.py")

    ok = sum(results)
    print(f"\n{ok}/{len(results)} checks passed.")
    if ok == len(results):
        print("All good. Next:  python pipeline.py --demo   then   python pipeline.py")
    sys.exit(0 if ok == len(results) else 1)


if __name__ == "__main__":
    main()
