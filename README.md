# AutoTube: free automated YouTube Shorts channel

Every day: finds trending topics -> Gemini writes the script -> edge-tts voices it ->
Pexels stock footage -> FFmpeg edits with captions -> uploads to YouTube. All free.

## One-time setup (about 20 minutes)

1. **Install** Python 3.10+ and FFmpeg, then `pip install -r requirements.txt`
2. **Gemini key** (free): https://aistudio.google.com/apikey
3. **Pexels key** (free): https://www.pexels.com/api/
4. Copy `.env.example` to `.env` and paste both keys in.
5. **YouTube access** (free):
   - Go to https://console.cloud.google.com, create a project, enable **YouTube Data API v3**
   - OAuth consent screen -> External -> add yourself as a test user
   - **Important:** then click "Publish app" (In production). If you leave it in "Testing",
     your login expires every 7 days and the automation silently stops.
   - Credentials -> Create OAuth client ID -> **Desktop app** -> download JSON,
     save it here as `client_secret.json`
   - Run `python youtube_auth.py`, log in with your channel's Google account -> creates `token.json`

## Test it
    python pipeline.py --no-upload     # makes output/<date>.mp4, check it
    python pipeline.py                 # full run, uploads as PRIVATE

Watch the first several uploads in YouTube Studio. When you like the quality, set
`PRIVACY_STATUS=public` in `.env`.

## Make it daily and automatic (free)

**Option A: GitHub Actions (PC can stay off)**
1. Push this folder to a GitHub repo (`.env`, `token.json`, `client_secret.json` are git-ignored)
2. Repo -> Settings -> Secrets and variables -> Actions -> add secrets:
   `GEMINI_API_KEY`, `PEXELS_API_KEY`, `YT_TOKEN_JSON` (paste the whole contents of token.json)
3. Optional: add a repository *variable* `PRIVACY_STATUS` = `public`
4. Edit the cron time in `.github/workflows/daily.yml`. Test with Actions -> daily-video -> Run workflow.

**Option B: your own PC.** Windows Task Scheduler or Linux/macOS cron running `python pipeline.py` daily.

## If something breaks
- **Gemini model error / 429:** open AI Studio, copy a model name that shows a free tier, set `GEMINI_MODEL`.
- **edge-tts fails on GitHub Actions:** it's an unofficial endpoint and cloud IPs are sometimes blocked.
  Run it on your own PC (Option B), or swap in Piper TTS (free, offline).
- **Reddit returns nothing:** normal on cloud IPs; Google News + Hacker News still work.
- **Upload is locked private:** Google's docs conflict on whether unverified API projects are still
  restricted. If it happens, apply for an API audit via the form linked in the videos.insert docs.
- Free API limits change. Check the Gemini rate-limits page and your Google Cloud quota page.

## Keeping the channel monetizable
YouTube demonetizes channels full of near-identical template videos. The script already rotates 6 formats and
tells the LLM to add a point of view, but you should also: keep one clear niche, review videos for the first
weeks, avoid health/finance/legal topics, and tweak `FORMATS` in pipeline.py to fit your voice.
