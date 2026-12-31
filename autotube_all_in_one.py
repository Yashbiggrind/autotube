#!/usr/bin/env python3
"""
AUTOTUBE ALL-IN-ONE  (single file, hand this whole file to any AI or developer)
==============================================================================

GOAL
  Fully automatic YouTube video maker: topic -> long script (3-5+ min) -> scene plan ->
  AI images in a "cinematic 3D animated short" look -> voice-over -> animated camera moves ->
  word-by-word captions -> final MP4 + title/description/tags/thumbnail.
  Style preset "zackd_3d" targets the look of fast-paced, cinematically lit 3D animated
  shorts/explainers (the style popularised by channels like Zack D. Films).

HONEST LIMITS (read before promising anything to anyone)
  * A 100% identical result is not achievable with free tools. Those channels use paid teams
    animating in Blender (character animation, simulations, lookdev). This file produces the
    closest FREE approximation: consistent stylised 3D-render stills + smooth camera motion +
    fast cuts + punchy captions. Real motion needs a video model (see AI_VIDEO notes below) or Blender.
  * Make ORIGINAL scripts/characters. Style is free to emulate; another creator's stories,
    characters and footage are not. YouTube also demonetises mass-produced, repetitive
    "inauthentic" content, so vary topics and add real editorial value.
  * Model names / free-tier limits change often. Everything is overridable from .env.

EASIEST START (100% free, about 5 minutes)
  1. Install Python 3.10+ and ffmpeg   (Windows: winget install Gyan.FFmpeg | Mac: brew install ffmpeg | Linux: sudo apt install ffmpeg)
  2. Run:  python autotube_all_in_one.py        <- guided: installs packages, helps you get ONE free key, asks for a topic
  Free forever parts (no key, no card): voice (edge-tts), images (Pollinations + AI Horde), facts (Wikipedia), editing (ffmpeg).
  The only thing you must get is ONE free text-AI key (Gemini, Groq, Cerebras or OpenRouter, no credit card). More keys = fewer limits.
  Free tiers have daily limits that change; the file rotates keys/models/providers and resumes automatically if one runs out.

QUICK START (manual)
  pip install requests python-dotenv edge-tts pillow
  install ffmpeg (must be on PATH, with libass for captions)
  create .env (all keys optional, add as many as you can; comma-separate multiple keys):
      # --- text LLMs ---
      GEMINI_API_KEY=k1,k2        GROQ_API_KEY=...      CEREBRAS_API_KEY=...
      MISTRAL_API_KEY=...         GITHUB_TOKEN=...      NVIDIA_API_KEY=...
      OPENROUTER_API_KEY=...
      LLM_ORDER=gemini,cerebras,groq,mistral,github,nvidia,openrouter
      GROQ_MODELS=openai/gpt-oss-120b,llama-3.3-70b-versatile      # any <NAME>_MODELS
      # --- images (order: IMAGE_ORDER) ---
      CF_ACCOUNT_ID=...  CF_API_TOKEN=...      # Cloudflare Workers AI (FLUX schnell)
      TOGETHER_API_KEY=...                     # FLUX.1-schnell-Free (if still offered)
      HF_TOKEN=...                             # Hugging Face inference
      PEXELS_API_KEY=...  PIXABAY_API_KEY=...  # stock-photo fallback
      IMAGE_ORDER=cloudflare,together,huggingface,pollinations,horde,pexels,pixabay
      # --- video/voice ---
      TTS_VOICE=en-US-GuyNeural   TTS_RATE=+8%   FPS=24   MUSIC_FILE=path/to/bgm.mp3
  python autotube_all_in_one.py selftest
  python autotube_all_in_one.py make "How black holes actually work" --minutes 4 --format 16:9
  python autotube_all_in_one.py make "5 facts about the Titanic" --minutes 1 --format 9:16
  python autotube_all_in_one.py patch      # retrofit an EXISTING pipeline.py / visuals.py (see bottom)

PIPELINE API (importable)
  call_llm, call_llm_json, extract_json, write_long_script, split_script, plan_visuals,
  generate_image, make_video, package_metadata, patch_project

SPEED / QUALITY SWITCHES (.env)
  WORKERS=3                images + voice for all scenes are prepared in parallel (raise to 5 if keys allow)
  TTS_ENGINE=kokoro        better local voice (pip install kokoro soundfile; falls back to edge-tts)
  HERO_SHOTS=2 + VIDEO_SPACE=<user/space> [VIDEO_API=/generate] [HF_TOKEN=...]
                           first N scenes use a real AI image-to-video model on a free Hugging Face Space
                           (pip install gradio_client). Find the right api_name with
                           Client("<space>").view_api(). Any failure falls back to the normal render.

SHORTS MODE (10-40 s, retention-engineered)  <-- the main mode now
  python autotube_all_in_one.py short "Why octopuses have three hearts" --seconds 30
  Hook (first 2 s, 6 formulas -> LLM judge picks best), cut every ~2 s, 2-word captions with
  number/keyword highlight, hook text card, synthesized whoosh/thud sound design, ~2.6 words/s pace,
  and a SEAMLESS LOOP (last line flows into the hook, last frame = first frame). No "like & subscribe"
  ending: it breaks the loop. Facts are Wikipedia-verified (see FACT ENGINE).
  Optional 2.5D depth parallax (real depth-based camera motion instead of flat zooms):
      pip install numpy opencv-python torch transformers   and set PARALLAX=1

OPEN-SOURCE REPOS TO PLUG IN (verify license, maintenance and hardware needs yourself before use)
  Depth-Anything-V2 (DepthAnything/Depth-Anything-V2, loaded here via Hugging Face transformers) -> parallax
  Real-ESRGAN (xinntao/Real-ESRGAN)           -> upscale stills to crisp 1080p/4K before rendering
  LTX-Video (Lightricks/LTX-Video), Wan2.1 (Wan-Video/Wan2.1) -> image-to-video for 1-3 hero shots (GPU/Space)
  Kokoro-82M (hexgrad/Kokoro-82M)             -> better local TTS than edge-tts (swap in synth_voice)
  MoneyPrinterTurbo (harry0703/MoneyPrinterTurbo), ShortGPT (RayVentura/ShortGPT) -> reference pipelines to
                                                 borrow ideas from (b-roll search, subtitle styling, uploaders)
  Blender (bpy, headless)                     -> the only route to true 3D character animation

AI_VIDEO NOTES (optional upgrade for real motion, not wired in by default)
  Open video models (LTX-Video, Wan 2.x) run on free Hugging Face Spaces via `gradio_client`;
  they are queue-limited, so use them only for 1-3 hero shots per video, then fall back to
  the camera-move stills. Blender (free) headless is the only route to true 3D animation.
"""
import argparse, asyncio, base64, hashlib, io, json, os, random, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:
    import requests
except ImportError:                      # first run on a clean machine: install it automatically
    print("Installing 'requests' ...")
    subprocess.call([sys.executable, "-m", "pip", "install", "-q", "requests"])
    import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

HERE = Path(__file__).resolve().parent
COOLDOWN_FILE = Path(os.getenv("LLM_COOLDOWN_FILE", HERE / ".llm_cooldown.json"))
TIMEOUT = int(os.getenv("LLM_TIMEOUT", "120"))
ROUNDS = int(os.getenv("LLM_ROUNDS", "3"))
MAX_WAIT = int(os.getenv("LLM_MAX_WAIT", "90"))
DAY = 24 * 3600


# =============================================================================
# 1. COOLDOWN STORE + ERRORS
# =============================================================================
class ProviderError(Exception):
    def __init__(self, msg, status=None, retry_after=None):
        super().__init__(msg)
        self.status, self.retry_after = status, retry_after


def _load_cd():
    try:
        return json.loads(COOLDOWN_FILE.read_text())
    except Exception:
        return {}


def _save_cd(d):
    try:
        now = time.time()
        d = {k: v for k, v in d.items() if v > now}
        tmp = COOLDOWN_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d))
        tmp.replace(COOLDOWN_FILE)
    except Exception:
        pass


def _cool(scope, seconds):
    d = _load_cd()
    d[scope] = time.time() + seconds
    _save_cd(d)


def _remaining(scopes):
    d, now = _load_cd(), time.time()
    return max([d.get(s, 0) - now for s in scopes] + [0])


def _cooldown_for(e):
    """-> (seconds, 'key'|'slot')"""
    t = str(e).lower()
    if e.retry_after:
        return min(max(int(e.retry_after) + 2, 5), 6 * 3600), "slot"
    if e.status == 429:
        return (6 * 3600 if ("perday" in t or "per day" in t or "daily" in t) else 70), "slot"
    if e.status in (401, 403):
        return DAY, "key"
    if e.status == 404:
        return DAY, "slot"
    if e.status == 400:
        return 600, "slot"
    return 60, "slot"


def _raise_http(r):
    ra = None
    try:
        ra = float(r.headers.get("retry-after", ""))
    except ValueError:
        pass
    raise ProviderError(f"HTTP {r.status_code}: {r.text[:300]}", r.status_code, ra)


def _post(url, headers, payload):
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise ProviderError(f"network: {e}")
    if r.status_code != 200:
        _raise_http(r)
    return r.json()


# =============================================================================
# 2. TEXT LLM CHAIN (many providers x many keys x many models, per-slot cooldown)
# =============================================================================
PROVIDER_SPECS = {
    "gemini": dict(kind="gemini", keys=["GEMINI_API_KEY", "GOOGLE_API_KEY"],
                   url="https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                   models=["google/gemma-4-26b-a4b-it:free"]),
    "cerebras": dict(kind="openai", keys=["CEREBRAS_API_KEY"],
                     url="https://api.cerebras.ai/v1/chat/completions",
                     models=["gpt-oss-120b", "llama-3.3-70b"]),
    "groq": dict(kind="openai", keys=["GROQ_API_KEY"],
                 url="https://api.groq.com/openai/v1/chat/completions",
                 models=["openai/gpt-oss-20b"]),
    "mistral": dict(kind="openai", keys=["MISTRAL_API_KEY"],
                    url="https://api.mistral.ai/v1/chat/completions",
                    models=["mistral-small-latest", "open-mistral-nemo"]),
    "github": dict(kind="openai", keys=["GITHUB_TOKEN", "GITHUB_MODELS_TOKEN"],
                   url="https://models.github.ai/inference/chat/completions",
                   models=["openai/gpt-4.1-mini", "openai/gpt-4o-mini"]),
    "nvidia": dict(kind="openai", keys=["NVIDIA_API_KEY"],
                   url="https://integrate.api.nvidia.com/v1/chat/completions",
                   models=["meta/llama-3.3-70b-instruct"]),
    "pollinations": dict(kind="openai", keys=[], keyless=True,   # best-effort, no key; may be limited/unavailable
                         url="https://text.pollinations.ai/openai", models=["openai"]),
    "openrouter": dict(kind="openai", keys=["OPENROUTER_API_KEY"],
                       url="https://openrouter.ai/api/v1/chat/completions",
                       models=["google/gemma-4-26b-a4b-it:free"], extra_headers={"X-Title": "AutoTube"}),
}
DEFAULT_ORDER = "gemini,cerebras,groq,mistral,github,nvidia,openrouter,pollinations"


def _keys_for(env_names):
    out = []
    for env in env_names:
        v = os.getenv(env)
        if v:
            out += [k.strip() for k in v.split(",") if k.strip()]
    return out


def _slots():
    slots = []
    for name in [p.strip() for p in os.getenv("LLM_ORDER", DEFAULT_ORDER).split(",")]:
        spec = PROVIDER_SPECS.get(name)
        keys = (_keys_for(spec["keys"]) or ([""] if spec.get("keyless") else [])) if spec else []
        if not keys:
            continue
        env_m = os.getenv(f"{name.upper()}_MODELS") or os.getenv(f"{name.upper()}_MODEL")
        models = [m.strip() for m in env_m.split(",")] if env_m else spec["models"]
        for model in models:
            for ki, key in enumerate(keys):
                slots.append(dict(provider=name, spec=spec, key=key, model=model,
                                  key_scope=f"{name}|key{ki}", slot_scope=f"{name}|key{ki}|{model}"))
    return slots


def _sys(system, json_mode):
    s = system or ""
    if json_mode:
        s += "\nReturn ONLY valid JSON. No markdown fences, no commentary."
    return s.strip() or None


def _clean(text):
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def _call_gemini(slot, prompt, system, json_mode, temperature, max_tokens):
    payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
               "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens}}
    s = _sys(system, json_mode)
    if s:
        payload["systemInstruction"] = {"parts": [{"text": s}]}
    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"
    data = _post(slot["spec"]["url"].format(model=slot["model"]),
                 {"x-goog-api-key": slot["key"], "Content-Type": "application/json"}, payload)
    return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])


def _call_openai(slot, prompt, system, json_mode, temperature, max_tokens):
    msgs = []
    s = _sys(system, json_mode)
    if s:
        msgs.append({"role": "system", "content": s})
    msgs.append({"role": "user", "content": prompt})
    headers = {"Content-Type": "application/json"}
    if slot["key"]:
        headers["Authorization"] = f"Bearer {slot['key']}"
    headers.update(slot["spec"].get("extra_headers", {}))
    payload = {"model": slot["model"], "messages": msgs, "temperature": temperature, "max_tokens": max_tokens}
    if slot["provider"] == "groq": payload["reasoning_effort"] = "low"
    data = _post(slot["spec"]["url"], headers, payload)
    return data["choices"][0]["message"].get("content") or ""


CALLERS = {"gemini": _call_gemini, "openai": _call_openai}


def extract_json(text):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", _clean(text), flags=re.I).strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    m = re.search(r"(\{.*\}|\[.*\])", t, re.S)
    if not m:
        raise ValueError("no JSON found in model output")
    return json.loads(m.group(1))


def _run(prompt, system, json_mode, validate=None, temperature=0.8, max_tokens=2048):
    slots = _slots()
    if not slots:
        raise RuntimeError("No LLM API keys found in .env (GEMINI_API_KEY, GROQ_API_KEY, "
                           "CEREBRAS_API_KEY, MISTRAL_API_KEY, GITHUB_TOKEN, NVIDIA_API_KEY, OPENROUTER_API_KEY)")
    errors = []
    for _ in range(ROUNDS):
        ready = [s for s in slots if _remaining([s["key_scope"], s["slot_scope"]]) <= 0]
        if not ready:
            wait = min(_remaining([s["key_scope"], s["slot_scope"]]) for s in slots)
            if wait > MAX_WAIT:
                errors.append(f"all slots cooling, soonest back in {int(wait)}s")
                break
            print(f"[llm] all slots cooling, waiting {int(wait) + 1}s")
            time.sleep(wait + 1 + random.random())
            continue
        for s in ready:
            label = f"{s['provider']}/{s['model']}/{s['key_scope'].split('|')[1]}"
            try:
                text = _clean(CALLERS[s["spec"]["kind"]](s, prompt, system, json_mode, temperature, max_tokens))
                if not text:
                    raise ProviderError("empty response")
                if validate:
                    validate(text)
                print(f"[llm] {label} OK")
                return text
            except ProviderError as e:
                secs, scope = _cooldown_for(e)
                _cool(s["key_scope"] if scope == "key" else s["slot_scope"], secs)
                print(f"[llm] {label} failed ({str(e)[:110]}) -> parked {secs}s")
                errors.append(f"{label}: {e}")
            except Exception as e:
                _cool(s["slot_scope"], 15)
                print(f"[llm] {label} bad output ({str(e)[:90]}) -> next slot")
                errors.append(f"{label}: {e}")
    raise RuntimeError("All LLM providers failed:\n" + "\n".join(errors[-12:]))


def call_llm(prompt, *args, **kwargs):
    system = args[0] if args else (kwargs.get("system") or kwargs.get("system_prompt"))
    json_mode = bool(kwargs.get("json_mode") or kwargs.get("expect_json"))
    return _run(prompt, system, json_mode, validate=extract_json if json_mode else None,
                temperature=kwargs.get("temperature", 0.8), max_tokens=kwargs.get("max_tokens", 8192))


def call_llm_json(prompt, system=None, **kw):
    return extract_json(_run(prompt, system, True, validate=extract_json,
                             temperature=kw.get("temperature", 0.7), max_tokens=kw.get("max_tokens", 8192)))


# =============================================================================
# 3. STYLE PRESETS  (edit these to tune the look; this is the "style bible")
# =============================================================================
STYLE_PRESETS = {
    "zackd_3d": dict(
        narration=("fast-paced, punchy, curiosity-driven storytelling. Open with a shocking hook in the first "
                   "sentence, use short sentences, concrete numbers, 'what if' escalation, open loops, and "
                   "re-hooks every 20-30 seconds. Conversational, confident, a little dramatic."),
        image_suffix=("3D semi-realistic animation, smooth plastic-like textures, soft studio lighting, "
                      "realistic shadows, clean minimal environment, vibrant blue and teal gradient backgrounds, "
                      "shallow depth of field, exaggerated object scale, scientific visualization style, "
                      "no text, no logos, no photorealism"),
        words_per_scene=13,
        cameras=["push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "shake"],
    ),
    "shorts_viral": dict(
        narration=("hyper-fast, curious, conversational. Plain words (grade 5-6), short spoken sentences, "
                   "concrete numbers, direct 'you' address. Zero filler, zero greetings."),
        image_suffix=("3D render of a stickman character with simple human features, full body front view, standing in a detailed post-apocalyptic city background, zombie horde in the distance, cinematic lighting, dramatic shadows, smooth plastic-like textures, vibrant teal and orange color grading, highly detailed, no text, no logos"),
        words_per_scene=6,
        cameras=["push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "shake"],
    ),
    "documentary": dict(
        narration="calm, authoritative, cinematic documentary narration with a strong hook.",
        image_suffix="photorealistic cinematic still, natural lighting, 35mm film look, 4k, no text, no watermark",
        words_per_scene=18,
        cameras=["push_in", "pull_out", "pan_left", "pan_right"],
    ),
}

FORMATS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}



# =============================================================================
# 3b. FACT ENGINE: ground every video in VERIFIED, surprising facts (LLMs invent "secret facts")
# =============================================================================
def _wiki(params):
    r = requests.get("https://en.wikipedia.org/w/api.php", params={**params, "format": "json", "formatversion": 2},
                     headers={"User-Agent": "AutoTube/1.0 (educational video project)"}, timeout=30)
    r.raise_for_status()
    return r.json()


def _norm(s):
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", s.lower()).split())


def research_facts(topic, n=12, max_pages=5):
    """Pulls Wikipedia article text, asks the LLM for surprising facts using ONLY that text, then keeps a
    fact only if its supporting quote really appears in the source. Returns [{'fact','source','url'}]."""
    try:
        hits = _wiki({"action": "query", "list": "search", "srsearch": topic, "srlimit": max_pages})["query"]["search"]
    except Exception as e:
        print(f"[facts] Wikipedia unreachable ({str(e)[:80]}); continuing without verified facts")
        return []
    docs = []
    for h in hits:
        try:
            pg = _wiki({"action": "query", "prop": "extracts", "explaintext": 1, "titles": h["title"]})["query"]["pages"][0]
            if pg.get("extract"):
                docs.append({"title": pg["title"], "text": pg["extract"][:7000]})
        except Exception:
            continue
    if not docs:
        return []
    src = "\n\n".join(f"### SOURCE: {d['title']}\n{d['text']}" for d in docs)
    data = call_llm_json(
        f"From ONLY the sources below, pick the {n} most surprising, specific, little-known facts about '{topic}' "
        f"(unusual numbers, counter-intuitive truths, odd origins, records, ironies). Never use outside knowledge. "
        f'Return JSON: {{"facts": [{{"fact": str, "source": str (exact SOURCE title), "quote": str '
        f"(an EXACT verbatim snippet of 6-18 words from that source that proves the fact)}}]}}\n\n{src}",
        max_tokens=2048)
    out = []
    for f in (data["facts"] if isinstance(data, dict) else data):
        doc = next((d for d in docs if d["title"] == f.get("source")), None)
        if doc and _norm(f.get("quote", "")) and _norm(f["quote"]) in _norm(doc["text"]):
            out.append({"fact": f["fact"], "source": doc["title"],
                        "url": "https://en.wikipedia.org/wiki/" + doc["title"].replace(" ", "_")})
    print(f"[facts] {len(out)}/{len(data['facts']) if isinstance(data, dict) else len(data)} facts passed quote verification")
    return out


# =============================================================================
# 4. SCRIPT + SCENE PLAN + METADATA
# =============================================================================
def write_long_script(topic, minutes=4, wpm=150, system=None, style="zackd_3d", facts=None):
    """Outline -> one LLM call per section -> top-up if short. Returns dict with 'script', 'words'."""
    st = STYLE_PRESETS[style]["narration"]
    target = int(minutes * wpm)
    n = max(6, int(minutes * 2))
    fx = ("VERIFIED FACTS (use ONLY these for factual claims; reveal them as shocking twists; never invent numbers, dates or names):\n" + "\n".join(f"- {f['fact']}" for f in facts) + "\n") if facts else ""
    outline = call_llm_json(
        f"Topic: {topic}\n{fx}Plan a {minutes}-minute video. Style: {st}\n"
        f'Return JSON: {{"title": str, "hook": str, "sections": [{{"heading": str, "points": [str]}}]}} '
        f"with exactly {n} sections. First section = the hook, last = payoff + short call to action.", system)
    secs = outline["sections"][:n]
    per = target // len(secs)
    out, prev = [], ""
    for i, sec in enumerate(secs):
        txt = call_llm(
            f"{fx}Video title: {outline.get('title', topic)}\nSection {i + 1}/{len(secs)}: {sec['heading']}\n"
            f"Key points: {sec.get('points')}\nPrevious section ended: {prev[-300:] or '(start of video)'}\n\n"
            f"Write ONLY the spoken narration for this section, about {per} words (minimum {int(per * .9)}). "
            f"Style: {st} Original wording, no headings, no stage directions, no emojis, no repetition.", system)
        out.append({"heading": sec["heading"], "text": txt.strip()})
        prev = txt
    words = sum(len(s["text"].split()) for s in out)
    if words < target * 0.88:
        for i in sorted(range(len(out)), key=lambda k: len(out[k]["text"].split()))[:3]:
            out[i]["text"] = call_llm(
                f"Extend this narration by about {int((target - words) / 3)} words with fresh detail and "
                f"storytelling. Return the FULL revised narration only.\n\n{out[i]['text']}", system).strip()
        words = sum(len(s["text"].split()) for s in out)
    return {"title": outline.get("title", topic), "hook": outline.get("hook", ""), "sections": out,
            "script": "\n\n".join(s["text"] for s in out), "words": words, "est_minutes": round(words / wpm, 1)}


call_llm_long = write_long_script


HOOK_FORMULAS = [
    "Contradiction: tell them something they believe is wrong ('X is not what you think')",
    "Impossible number: open with one specific, shocking number",
    "Loss/warning: 'Never do X until you know this'",
    "Mystery: 'Nobody can fully explain why ...'",
    "Direct challenge: 'You've been doing X wrong your whole life'",
    "In medias res: start at the most extreme moment of the story",
]


def write_short_script(topic, seconds=30, facts=None, system=None):
    """10-40 s script engineered for retention: judged hook, escalating beats, re-hook, payoff that loops."""
    seconds = max(10, min(40, int(seconds)))
    target = int(seconds * 0.9 * 2.6)          # ~2.6 spoken words/s, minus cut padding
    fx = ("VERIFIED FACTS (use ONLY these for factual claims, never invent numbers/dates/names):\n"
          + "\n".join(f"- {f['fact']}" for f in facts) + "\n") if facts else ""
    hooks = call_llm_json(
        f"Topic: {topic}\n{fx}Write 6 hooks, one per formula, each MAX 9 words, spoken in the first 2 seconds of a "
        f"vertical short. They must be TRUE to the facts (no fake promises). Formulas:\n- "
        + "\n- ".join(HOOK_FORMULAS) + '\nReturn JSON: {"hooks": [str]}', system)["hooks"]
    best = call_llm_json(
        f"Hooks:\n- " + "\n- ".join(hooks) + "\nScore each 1-10 for curiosity gap, specificity, emotional jolt, "
        "brevity and honesty. Pick the best and sharpen it (max 9 words, still honest). "
        'Return JSON: {"best": str}', system)["best"].strip()
    st = STYLE_PRESETS["shorts_viral"]["narration"]
    txt = ""
    for _ in range(2):
        txt = call_llm(
            f"{fx}Topic: {topic}\nWrite the narration of a {seconds}-second vertical short, about {target} words "
            f"(allowed {int(target * .85)}-{int(target * 1.15)}). Style: {st}\nRules:\n"
            f"1. Line 1 is EXACTLY this hook: {best}\n"
            "2. Then 3-5 beats, each 1-2 sentences of max 12 words; every beat reveals a NEW surprising fact or "
            "escalates the last one.\n"
            "3. Open one loop early (promise a twist) and pay it off at the end. Re-hook around the middle "
            "(a 'but here is the crazy part' style turn, in your own words).\n"
            "4. The LAST line must ask the viewer a direct question (e.g., 'How would YOU survive this?').\n"
            "5. No greeting, no 'in this video', no 'like and subscribe', no emojis, no stage directions.\n"
            "Output one sentence per line, narration only.", system, temperature=0.9).strip()
        if target * 0.8 <= len(txt.split()) <= target * 1.2:
            break
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    words = sum(len(l.split()) for l in lines)
    return {"title": topic, "hook": best, "hooks_considered": hooks, "script": " ".join(lines),
            "sections": [{"heading": "short", "text": " ".join(lines)}],
            "words": words, "est_minutes": round(words / 2.6 / 60, 2)}


def split_script(script, words_per_scene=13):
    sents = re.split(r"(?<=[.!?])\s+", script.replace("\n", " ").strip())
    scenes, cur = [], []
    for s in sents:
        w = s.split()
        if cur and len(cur) + len(w) > words_per_scene * 1.5:
            scenes.append(" ".join(cur)); cur = []
        cur += w
        if len(cur) >= words_per_scene:
            scenes.append(" ".join(cur)); cur = []
    if cur:
        scenes.append(" ".join(cur))
    return scenes


def plan_visuals(narrations, topic, style="zackd_3d"):
    """Returns (character_sheet, [{'image_prompt','camera'}...]) one per narration."""
    st = STYLE_PRESETS[style]
    sheet = call_llm(
        f"Video topic: {topic}\nWrite a 2-sentence visual 'character and world sheet': invent ONE consistent "
        f"original main character (age, build, clothing, colours, hairstyle) and the recurring setting, so every "
        f"image looks like the same film. Plain description only.", temperature=0.7).strip()
    shots = []
    for i in range(0, len(narrations), 10):
        batch = narrations[i:i + 10]
        numbered = "\n".join(f"{k + 1}. {t}" for k, t in enumerate(batch))
        try:
            data = call_llm_json(
                f"Character/world sheet: {sheet}\nFor each numbered narration line write ONE vivid image prompt "
                f"(what is visible: subject, action, camera angle, lighting, emotion; max 45 words; no text in image) "
                f"and a camera move from {st['cameras']}. Vary angles; use close-ups, wide shots and dramatic "
                f"low angles. Return JSON: {{\"shots\": [{{\"image_prompt\": str, \"camera\": str}}]}} with exactly "
                f"{len(batch)} items.\n\n{numbered}")
            got = data["shots"] if isinstance(data, dict) else data
            assert len(got) == len(batch)
        except Exception as e:
            print(f"[plan] batch fallback ({str(e)[:80]})")
            got = [{"image_prompt": t, "camera": random.choice(st["cameras"])} for t in batch]
        for g in got:
            cam = g.get("camera") if g.get("camera") in st["cameras"] else random.choice(st["cameras"])
            shots.append({"image_prompt": str(g.get("image_prompt", ""))[:400], "camera": cam})
    return sheet, shots


def package_metadata(topic, script_text, style="zackd_3d"):
    return call_llm_json(
        f"Topic: {topic}\nScript start: {script_text[:1200]}\nReturn JSON with: titles (5 click-worthy but honest "
        f"titles under 70 chars), description (SEO, 150-250 words, first 2 lines hook), tags (15 strings), "
        f"hook_line (str), thumbnail_prompt (one image prompt for a bold 3D-render thumbnail: expressive subject, "
        f"strong contrast, empty space for text, no text in image).")


# =============================================================================
# 5. IMAGE CHAIN (free providers, rotating, cached, with stock + gradient fallback)
# =============================================================================
def _size_for(fmt):
    w, h = FORMATS[fmt]
    return (1280, 720) if w > h else ((720, 1280) if h > w else (1024, 1024))


def _get_bytes(url, headers=None, params=None):
    try:
        r = requests.get(url, headers=headers, params=params, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise ProviderError(f"network: {e}")
    if r.status_code != 200:
        _raise_http(r)
    if not r.headers.get("content-type", "").startswith("image"):
        raise ProviderError(f"not an image: {r.text[:120]}")
    return r.content


def _img_cloudflare(prompt, w, h, seed, q):
    acc, tok = os.getenv("CF_ACCOUNT_ID"), os.getenv("CF_API_TOKEN")
    if not (acc and tok):
        raise ProviderError("no Cloudflare creds", 401)
    d = _post(f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell",
              {"Authorization": f"Bearer {tok}"}, {"prompt": prompt[:2000], "steps": 6, "seed": seed})
    return base64.b64decode(d["result"]["image"])


def _img_together(prompt, w, h, seed, q):
    key = os.getenv("TOGETHER_API_KEY")
    if not key:
        raise ProviderError("no Together key", 401)
    d = _post("https://api.together.xyz/v1/images/generations", {"Authorization": f"Bearer {key}"},
              {"model": os.getenv("TOGETHER_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell-Free"),
               "prompt": prompt, "width": w, "height": h, "steps": 4, "n": 1, "seed": seed,
               "response_format": "b64_json"})
    return base64.b64decode(d["data"][0]["b64_json"])


def _img_huggingface(prompt, w, h, seed, q):
    tok = os.getenv("HF_TOKEN")
    if not tok:
        raise ProviderError("no HF token", 401)
    model = os.getenv("HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")
    try:
        r = requests.post(f"https://router.huggingface.co/hf-inference/models/{model}",
                          headers={"Authorization": f"Bearer {tok}"},
                          json={"inputs": prompt, "parameters": {"width": w, "height": h}}, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise ProviderError(f"network: {e}")
    if r.status_code != 200:
        _raise_http(r)
    return r.content


def _img_pollinations(prompt, w, h, seed, q):
    from urllib.parse import quote
    return _get_bytes(f"https://image.pollinations.ai/prompt/{quote(prompt[:900])}",
                      params={"width": w, "height": h, "seed": seed, "nologo": "true", "model": "flux"})


def _img_horde(prompt, w, h, seed, q):
    """AI Horde: free, crowdsourced, anonymous key works but is slow/queued."""
    w, h = (1024, 576) if w > h else ((576, 1024) if h > w else (1024, 1024))  # horde needs multiples of 64
    hd = {"apikey": os.getenv("HORDE_API_KEY", "0000000000"), "Client-Agent": "autotube:1.0:anon"}
    job = _post("https://aihorde.net/api/v2/generate/async", hd,
                {"prompt": prompt[:900], "params": {"width": w, "height": h, "steps": 25, "n": 1}, "nsfw": False})
    jid, t0 = job["id"], time.time()
    while time.time() - t0 < 240:
        time.sleep(6)
        c = requests.get(f"https://aihorde.net/api/v2/generate/check/{jid}", timeout=30).json()
        if c.get("done"):
            st = requests.get(f"https://aihorde.net/api/v2/generate/status/{jid}", timeout=60).json()
            img = st["generations"][0]["img"]
            return requests.get(img, timeout=60).content if img.startswith("http") else base64.b64decode(img)
    raise ProviderError("horde timeout")


def _img_pexels(prompt, w, h, seed, q):
    key = os.getenv("PEXELS_API_KEY")
    if not key:
        raise ProviderError("no Pexels key", 401)
    r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": key},
                     params={"query": q, "per_page": 8, "orientation": "landscape" if w > h else "portrait"},
                     timeout=TIMEOUT)
    if r.status_code != 200:
        _raise_http(r)
    ph = r.json().get("photos") or []
    if not ph:
        raise ProviderError("no pexels results", 404)
    return requests.get(random.choice(ph)["src"]["large2x"], timeout=TIMEOUT).content


def _img_pixabay(prompt, w, h, seed, q):
    key = os.getenv("PIXABAY_API_KEY")
    if not key:
        raise ProviderError("no Pixabay key", 401)
    r = requests.get("https://pixabay.com/api/", params={"key": key, "q": q[:90], "image_type": "photo",
                     "per_page": 10, "safesearch": "true"}, timeout=TIMEOUT)
    if r.status_code != 200:
        _raise_http(r)
    hits = r.json().get("hits") or []
    if not hits:
        raise ProviderError("no pixabay results", 404)
    return requests.get(random.choice(hits)["largeImageURL"], timeout=TIMEOUT).content


IMAGE_PROVIDERS = {"cloudflare": _img_cloudflare, "together": _img_together, "huggingface": _img_huggingface,
                   "pollinations": _img_pollinations, "horde": _img_horde,
                   "pexels": _img_pexels, "pixabay": _img_pixabay}
IMAGE_DEFAULT_ORDER = "cloudflare,together,huggingface,pollinations,horde,pexels,pixabay"


def _gradient(path, fmt):
    from PIL import Image
    W, H = FORMATS[fmt]
    a, b = [tuple(random.randint(20, 140) for _ in range(3)) for _ in range(2)]
    im = Image.new("RGB", (W, H))
    px = im.load()
    for y in range(H):
        t = y / H
        c = tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))
        for x in range(W):
            px[x, y] = c
    im.save(path, "JPEG", quality=90)


def generate_image(prompt, path, fmt="16:9", seed=None, stock_query=None):
    """Tries each free provider in IMAGE_ORDER with cooldowns; saves a JPEG to path. Returns provider name."""
    path = Path(path)
    if path.exists() and path.stat().st_size > 2000:
        return "cache"
    w, h = _size_for(fmt)
    seed = seed if seed is not None else random.randint(1, 10 ** 6)
    q = stock_query or " ".join(prompt.split()[:6])
    for name in [p.strip() for p in os.getenv("IMAGE_ORDER", IMAGE_DEFAULT_ORDER).split(",")]:
        fn = IMAGE_PROVIDERS.get(name)
        scope = f"img|{name}"
        if not fn or _remaining([scope]) > 0:
            continue
        try:
            raw = fn(prompt, w, h, seed, q)
            try:
                from PIL import Image
                Image.open(io.BytesIO(raw)).convert("RGB").save(path, "JPEG", quality=92)
            except ImportError:
                path.write_bytes(raw)
            print(f"[img] {name} OK")
            return name
        except ProviderError as e:
            secs, _ = _cooldown_for(e)
            _cool(scope, secs)
            print(f"[img] {name} failed ({str(e)[:90]}) -> parked {secs}s")
        except Exception as e:
            _cool(scope, 30)
            print(f"[img] {name} error ({str(e)[:90]})")
    print("[img] all providers failed -> gradient placeholder")
    _gradient(path, fmt)
    return "gradient"


# =============================================================================
# 6. VOICE (edge-tts, word timings) + CAPTIONS (ASS) + FFMPEG ASSEMBLY
# =============================================================================
def _run_ff(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {' '.join(cmd[:6])}...\n{r.stderr[-1500:]}")
    return r


def _duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


_ENC = None


def pick_encoder():
    """Tests GPU H.264 encoders with a tiny real encode; falls back to libx264. Force with VIDEO_ENCODER=..."""
    global _ENC
    if _ENC:
        return _ENC
    forced = os.getenv("VIDEO_ENCODER")
    for c in ([forced] if forced else ["h264_nvenc", "h264_qsv", "h264_amf", "h264_videotoolbox"]):
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=1280x720:d=0.5",
                            "-c:v", c, "-f", "null", "-"], capture_output=True)
        if r.returncode == 0:
            _ENC = c
            break
    else:
        _ENC = "libx264"
    print("[video] encoder:", _ENC)
    return _ENC


def _venc(final=False):
    e = pick_encoder()
    if e == "libx264":
        return ["-c:v", "libx264", "-preset", "slow" if final else "veryfast", "-crf", "17" if final else "14"]
    if e == "h264_nvenc":
        return ["-c:v", e, "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0"]
    if e == "h264_qsv":
        return ["-c:v", e, "-global_quality", "19"]
    if e == "h264_amf":
        return ["-c:v", e, "-quality", "quality", "-rc", "cqp", "-qp_i", "18", "-qp_p", "18"]
    return ["-c:v", e, "-b:v", "14M"]


async def _tts_async(text, mp3):
    import edge_tts
    kw = dict(voice=os.getenv("TTS_VOICE", "en-US-GuyNeural"), rate=os.getenv("TTS_RATE", "+8%"))
    try:
        comm = edge_tts.Communicate(text, boundary="WordBoundary", **kw)
    except TypeError:
        comm = edge_tts.Communicate(text, **kw)
    words = []
    with open(mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] in ("WordBoundary", "SentenceBoundary"):
                toks = ch["text"].split()
                st, du = ch["offset"] / 1e7, ch["duration"] / 1e7
                for k, tk in enumerate(toks):
                    words.append((tk, st + du * k / len(toks), du / len(toks)))
    return words


_KOKORO = None


def _tts_kokoro(text, mp3):
    """Local Kokoro-82M voice. No word timestamps, so caption timing is spread by word length."""
    import numpy as np, wave
    global _KOKORO
    if _KOKORO is None:
        from kokoro import KPipeline
        _KOKORO = KPipeline(lang_code=os.getenv("KOKORO_LANG", "a"))
    parts = [(a.detach().cpu().numpy() if hasattr(a, "detach") else np.asarray(a)).astype(np.float32)
             for _, _, a in _KOKORO(text, voice=os.getenv("KOKORO_VOICE", "af_heart"),
                                    speed=float(os.getenv("KOKORO_SPEED", "1.08")))]
    audio, sr = np.concatenate(parts), 24000
    wav = Path(str(mp3)).with_suffix(".wav")
    with wave.open(str(wav), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    _run_ff(["ffmpeg", "-y", "-i", str(wav), "-q:a", "2", str(mp3)])
    wav.unlink()
    dur, ws, t, out = len(audio) / sr, text.split(), 0.0, []
    tot = sum(len(w) + 2 for w in ws)
    for w in ws:
        d = dur * (len(w) + 2) / tot
        out.append((w, t, d)); t += d
    return out


def synth_voice(text, mp3, tries=3):
    if os.getenv("TTS_ENGINE", "").lower() == "kokoro":
        try:
            return _tts_kokoro(text, mp3)
        except Exception as e:
            print(f"[tts] kokoro failed ({str(e)[:90]}) -> edge-tts")
    for a in range(tries):
        try:
            return asyncio.run(_tts_async(text, str(mp3)))
        except Exception as e:
            print(f"[tts] attempt {a + 1} failed: {str(e)[:100]}")
            time.sleep(2 + a * 3)
    raise RuntimeError("edge-tts failed; check internet / pip install -U edge-tts")


def _ass_time(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _hl(w):
    key = bool(re.search(r"\d", w)) or len(re.sub(r"\W", "", w)) >= 9 or w.endswith(("!", "?"))
    w = w.upper().replace("{", "").replace("}", "")
    return "{\\1c&H0000F0FF&}" + w + "{\\1c&H00FFFFFF&}" if key else w


def build_ass(timeline, fmt, path, hook=None, chunk=3):
    """timeline = [(word, start_s, end_s)] in global time. Pop-in captions, number/long-word highlight,
    optional red hook card for the first ~2.2 s."""
    W, H = FORMATS[fmt]
    fs = int(H / (13 if W > H else 17))
    mv = int(H * (0.09 if W > H else 0.22))
    mvh = int(H * (0.08 if W > H else 0.10))
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,"
            "Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,"
            f"MarginV,Encoding\nStyle: Default,Arial Black,{fs},&H00FFFFFF,&H0000F0FF,&H00000000,&H64000000,"
            f"-1,0,0,0,100,100,0,0,1,{max(4, fs // 12)},2,2,60,60,{mv},1\n"
            f"Style: Hook,Arial Black,{int(fs * 1.2)},&H00FFFFFF,&H00FFFFFF,&H000000E0,&H64000000,"
            f"-1,0,0,0,100,100,0,0,3,14,0,8,60,60,{mvh},1\n\n[Events]\n"
            "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    lines = []
    if hook:
        t = hook.upper().replace("{", "").replace("}", "")
        lines.append(f"Dialogue: 1,{_ass_time(0)},{_ass_time(2.2)},Hook,,0,0,0,,"
                     f"{{\\fad(0,150)\\fscx90\\fscy90\\t(0,140,\\fscx108\\fscy108)\\t(140,260,\\fscx100\\fscy100)}}{t}")
    for i in range(0, len(timeline), chunk):
        ch = timeline[i:i + chunk]
        end = timeline[i + chunk][1] if i + chunk < len(timeline) else ch[-1][2] + 0.15
        txt = " ".join(_hl(w) for w, _, _ in ch)
        lines.append(f"Dialogue: 0,{_ass_time(ch[0][1])},{_ass_time(end)},Default,,0,0,0,,"
                     f"{{\\fscx80\\fscy80\\t(0,90,\\fscx100\\fscy100)}}{txt}")
    Path(path).write_text(head + "\n".join(lines), encoding="utf-8")


def _cam(cam, N):
    c, r, t = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)", f"on/{N}"
    table = {"push_in": (f"1+0.16*{t}", c, r), "pull_out": (f"1.16-0.16*{t}", c, r),
             "pan_left": ("1.14", f"(iw-iw/zoom)*(1-{t})", r), "pan_right": ("1.14", f"(iw-iw/zoom)*{t}", r),
             "tilt_up": ("1.14", c, f"(ih-ih/zoom)*(1-{t})"), "tilt_down": ("1.14", c, f"(ih-ih/zoom)*{t}"),
             "shake": (f"1.08+0.1*{t}", f"{c}+iw*0.004*sin(on*1.9)", f"{r}+ih*0.004*cos(on*2.3)")}
    return table.get(cam, table["push_in"])


def render_scene(img, mp3, dur, cam, fmt, out):
    W, H = FORMATS[fmt]
    fps = int(os.getenv("FPS", "24"))
    N = max(2, int(dur * fps))
    z, x, y = _cam(cam, N)
    vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase:flags=lanczos,crop={W * 2}:{H * 2},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={N}:s={W}x{H}:fps={fps},unsharp=5:5:0.7:5:5:0.0,format=yuv420p")
    _run_ff(["ffmpeg", "-y", "-i", str(img), "-i", str(mp3), "-vf", vf, "-af", "apad",
             "-t", f"{dur:.3f}", *_venc(False),
             "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2", str(out)])


def render_ai_video(img, prompt, mp3, dur, fmt, out):
    """Real image-to-video via a Hugging Face Space (gradio_client). Needs VIDEO_SPACE; arg order via VIDEO_ARGS."""
    from gradio_client import Client, handle_file
    space = os.getenv("VIDEO_SPACE")
    if not space:
        raise RuntimeError("VIDEO_SPACE not set")
    client = Client(space, hf_token=os.getenv("HF_TOKEN")) if os.getenv("HF_TOKEN") else Client(space)
    args = [handle_file(str(img)) if a.strip() == "image" else prompt
            for a in os.getenv("VIDEO_ARGS", "image,prompt").split(",")]
    res = client.predict(*args, api_name=os.getenv("VIDEO_API", "/generate"))
    res = res[0] if isinstance(res, (list, tuple)) else res
    path = (res.get("video") or res.get("path")) if isinstance(res, dict) else res
    if isinstance(path, dict):
        path = path.get("video") or path.get("path")
    W, H = FORMATS[fmt]
    fps = int(os.getenv("FPS", "24"))
    _run_ff(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(path), "-i", str(mp3), "-vf",
             f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={fps},format=yuv420p",
             "-af", "apad", "-t", f"{dur:.3f}", "-map", "0:v", "-map", "1:a", *_venc(False),
             "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2", str(out)])


_DEPTH = None


def _depth_map(rgb):
    """Monocular depth via Depth-Anything-V2 (Hugging Face). Needs: pip install torch transformers pillow numpy."""
    global _DEPTH
    import numpy as np
    from PIL import Image
    if _DEPTH is None:
        from transformers import pipeline
        _DEPTH = pipeline("depth-estimation",
                          model=os.getenv("DEPTH_MODEL", "depth-anything/Depth-Anything-V2-Small-hf"))
    d = np.array(_DEPTH(Image.fromarray(rgb))["depth"]).astype("float32")
    return (d - d.min()) / (d.max() - d.min() + 1e-6)


def render_parallax(img, mp3, dur, cam, fmt, out, depth=None):
    """2.5D camera move: near pixels shift more than far pixels, so stills get real parallax. PARALLAX=1 to use."""
    import numpy as np, cv2
    W, H = FORMATS[fmt]
    fps = int(os.getenv("FPS", "24"))
    N = max(2, int(dur * fps))
    im = cv2.imread(str(img))
    h0, w0 = im.shape[:2]
    k = max(W / w0, H / h0)
    im = cv2.resize(im, (int(w0 * k) + 1, int(h0 * k) + 1), interpolation=cv2.INTER_LANCZOS4)
    y0, x0 = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2
    im = np.ascontiguousarray(im[y0:y0 + H, x0:x0 + W])
    if depth is None:
        depth = _depth_map(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
    depth = cv2.GaussianBlur(cv2.resize(depth.astype("float32"), (W, H)), (0, 0), 3)
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    dirs = {"pan_left": (-1, 0), "pan_right": (1, 0), "tilt_up": (0, -1), "tilt_down": (0, 1),
            "push_in": (0.6, 0), "pull_out": (-0.6, 0), "shake": (1, 0.4)}
    dx, dy = dirs.get(cam, (1, 0))
    A = 0.03 * W
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", "-i", str(mp3), "-af", "apad", "-t", f"{dur:.3f}", *_venc(False), "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2", str(out)]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(N):
            p = i / (N - 1)
            e = p * p * (3 - 2 * p)
            zoom = 1.10 + (0.12 * e if cam == "push_in" else (0.12 * (1 - e) if cam == "pull_out" else 0.05 * e))
            sx, sy = A * (2 * e - 1) * dx, A * (2 * e - 1) * dy
            if cam == "shake":
                sx += 0.004 * W * np.sin(i * 1.9)
                sy += 0.004 * H * np.cos(i * 2.3)
            mx = (gx - W / 2) / zoom + W / 2 + (depth - 0.5) * 2 * sx
            my = (gy - H / 2) / zoom + H / 2 + (depth - 0.5) * 2 * sy
            pr.stdin.write(cv2.remap(im, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).tobytes())
    finally:
        try:
            pr.stdin.close()
        except Exception:
            pass
    err = pr.stderr.read()
    if pr.wait():
        raise RuntimeError("parallax encode failed: " + err[-600:].decode(errors="ignore"))


def make_sfx_track(cuts, total, path, sr=44100):
    """Synthesised sound design (no assets needed): bass thud on the hook, whoosh on every cut. Needs numpy."""
    import numpy as np, wave
    out = np.zeros(int(total * sr) + sr, dtype=np.float32)
    rng = np.random.default_rng(7)

    def whoosh(d=0.26):
        m = int(d * sr)
        x = rng.standard_normal(m).astype(np.float32)
        k = np.linspace(0, 1, m)
        y = np.convolve(x, np.ones(40) / 40, mode="same") * (1 - k) + np.convolve(x, np.ones(6) / 6, mode="same") * k
        return (y * np.sin(np.pi * k) ** 2 * 1.8).astype(np.float32)

    t = np.arange(int(0.4 * sr)) / sr
    thud = (np.sin(2 * np.pi * 70 * t) * np.exp(-t * 9)).astype(np.float32)
    out[:len(thud)] += thud
    for c in cuts:
        w, a = whoosh(), max(0, int((c - 0.10) * sr))
        out[a:a + len(w)] += w[:len(out) - a]
    out /= max(1e-6, float(np.abs(out).max())) / 0.9
    pcm = (np.repeat(out[:, None], 2, axis=1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(sr); f.writeframes(pcm.tobytes())


def make_video(topic, minutes=4, fmt="16:9", style="zackd_3d", out_root="output", system=None,
               use_facts=True, seconds=None):
    """Full pipeline. seconds=10..40 switches to SHORTS mode. Resumable: re-run to reuse finished steps."""
    short = seconds is not None
    if short:
        seconds = max(10, min(40, int(seconds)))
    assert fmt in FORMATS and style in STYLE_PRESETS
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:50] or "video"
    wd = Path(out_root) / slug
    for d in ("img", "aud", "clips"):
        (wd / d).mkdir(parents=True, exist_ok=True)
    st = STYLE_PRESETS[style]

    # --- script
    sp = wd / "script.json"
    if sp.exists():
        script = json.loads(sp.read_text(encoding="utf-8"))
    else:
        facts = []
        if use_facts:
            fp = wd / "facts.json"
            if fp.exists():
                facts = json.loads(fp.read_text(encoding="utf-8"))
            else:
                facts = research_facts(topic, n=8 if short else 12)
                fp.write_text(json.dumps(facts, indent=2, ensure_ascii=False), encoding="utf-8")
        script = (write_short_script(topic, seconds, facts, system) if short
                  else write_long_script(topic, minutes, system=system, style=style, facts=facts))
        script["facts"] = facts
        sp.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[script] {script['words']} words" + (f" | hook: {script.get('hook')}" if short else ""))

    # --- scene plan
    pp = wd / "plan.json"
    narr = split_script(script["script"], st["words_per_scene"])
    if pp.exists():
        plan = json.loads(pp.read_text(encoding="utf-8"))
    else:
        sheet, shots = plan_visuals(narr, topic, style)
        plan = {"sheet": sheet, "shots": shots}
        pp.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    seed0 = int(hashlib.md5(slug.encode()).hexdigest()[:6], 16)
    pad = 0.12 if short else 0.25
    use_par = os.getenv("PARALLAX") == "1"

    # --- per scene: image + voice + clip
    def paths(i):
        return (wd / f"img/{i:03d}.jpg", wd / f"aud/{i:03d}.mp3", wd / f"aud/{i:03d}.json", wd / f"clips/{i:03d}.mp4")

    def prep(i):                       # image + voice for one scene (runs in parallel)
        img, mp3, wj, _ = paths(i)
        shot = plan["shots"][i]
        full = f"{shot['image_prompt']}. {plan['sheet']} {st['image_suffix']}"[:900]
        if short and i == len(narr) - 1 and i > 0 and not img.exists() and (wd / "img/000.jpg").exists():
            shutil.copy(wd / "img/000.jpg", img)          # last frame == first frame -> seamless loop
        generate_image(full, img, fmt, seed=seed0 + i % 3, stock_query=" ".join(narr[i].split()[:5]))
        if not (mp3.exists() and wj.exists()):
            wj.write_text(json.dumps(synth_voice(narr[i], mp3)))
        return i

    prep(0)
    with ThreadPoolExecutor(max_workers=max(1, int(os.getenv("WORKERS", "3")))) as ex:
        list(ex.map(prep, range(1, len(narr))))

    hero_n = int(os.getenv("HERO_SHOTS", "0")) if (short and os.getenv("VIDEO_SPACE")) else 0
    timeline, clips, cuts, t0 = [], [], [], 0.0
    for i, text in enumerate(narr):
        shot = plan["shots"][i]
        img, mp3, wj, clip = paths(i)
        words = json.loads(wj.read_text())
        dur = _duration(mp3) + pad
        if not clip.exists():
            try:
                if i < hero_n:
                    try:
                        render_ai_video(img, shot["image_prompt"], mp3, dur, fmt, clip)
                    except Exception as e:
                        print(f"[ai-video] hero shot {i} failed ({str(e)[:100]}) -> normal render")
                        clip.unlink(missing_ok=True)
                if not clip.exists():
                    (render_parallax if use_par else render_scene)(img, mp3, dur, shot["camera"], fmt, clip)
            except Exception as e:
                if not use_par:
                    raise
                print(f"[parallax] fallback to camera-move render: {str(e)[:120]}")
                clip.unlink(missing_ok=True)
                render_scene(img, mp3, dur, shot["camera"], fmt, clip)
        if not words:
            ws = text.split()
            words = [(w, dur * k / len(ws), dur / len(ws)) for k, w in enumerate(ws)]
        timeline += [(w, t0 + s_, t0 + s_ + d_) for w, s_, d_ in words]
        clips.append(clip)
        cuts.append(t0)
        t0 += _duration(clip)
        print(f"[scene {i + 1}/{len(narr)}] {t0:.0f}s")

    # --- concat + captions + sound design + music
    (wd / "list.txt").write_text("".join(f"file 'clips/{c.name}'\n" for c in clips))
    _run_ff(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "joined.mp4"], cwd=wd)
    build_ass(timeline, fmt, wd / "captions.ass", hook=script.get("hook") if short else None,
              chunk=2 if short else 3)
    inputs, fc, labels, idx = ["-i", "joined.mp4"], "[0:v]subtitles=captions.ass[v]", ["[0:a]"], 1
    music = os.getenv("MUSIC_FILE")
    if music and Path(music).exists():
        inputs += ["-stream_loop", "-1", "-i", str(Path(music).resolve())]
        fc += f";[{idx}:a]volume=0.07[m]"; labels.append("[m]"); idx += 1
    if short:
        try:
            make_sfx_track(cuts[1:], t0, wd / "sfx.wav")
            inputs += ["-i", "sfx.wav"]
            fc += f";[{idx}:a]volume=0.5[x]"; labels.append("[x]"); idx += 1
        except ImportError:
            print("[sfx] numpy missing -> no sound effects (pip install numpy)")
    if len(labels) > 1:
        fc += f";{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=0,volume={len(labels)},alimiter=limit=0.95[a]"
        amap = "[a]"
    else:
        amap = "0:a"
    _run_ff(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", amap, *_venc(True),
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest",
             "final.mp4"], cwd=wd)

    # --- metadata (+ thumbnail for long videos)
    meta = package_metadata(topic, script["script"], style)
    if isinstance(meta, dict):
        if script.get("facts"):
            meta["description"] = str(meta.get("description", "")) + "\n\nSources:\n" + "\n".join(
                sorted({f["url"] for f in script["facts"]}))
        if short:
            meta["description"] = str(meta.get("description", "")) + "\n\n#Shorts"
    (wd / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    if not short:
        try:
            generate_image(f"{meta.get('thumbnail_prompt', topic)}. {plan['sheet']} {st['image_suffix']}"[:900],
                           wd / "thumbnail.jpg", "16:9", seed=seed0)
        except Exception as e:
            print("[thumb] skipped:", e)
    total = _duration(wd / "final.mp4")
    if short and total > 40.5:
        print(f"[warn] {total:.1f}s is over 40s: lower --seconds or delete script.json/plan.json and re-run")
    print(f"\nDONE -> {wd / 'final.mp4'}  ({total:.1f}s)")
    return wd / "final.mp4"


# =============================================================================
# 7. PATCH TOOL (your original script, kept intact; for retrofitting an EXISTING project)
#    Run:  python autotube_all_in_one.py patch
#    It reroutes pipeline.call_llm through THIS file and disables flaky image functions in visuals.py.
# =============================================================================
def patch_project():
    import ast, py_compile
    ROOT = HERE
    PIPE, VIS = ROOT / "pipeline.py", ROOT / "visuals.py"
    OLD, NEW = "openai/gpt-oss-20b", "openai/gpt-oss-20b"
    MOD = Path(__file__).resolve().stem
    WRAPPER = ("\n\ndef call_llm(*args, **kwargs):\n"
               f'    """Routes to {MOD}: Gemini -> Cerebras -> Groq -> ... -> OpenRouter."""\n'
               f"    from {MOD} import call_llm as _chain\n"
               "    return _chain(*args, **kwargs)\n\n")

    def backup(p):
        b = p.with_suffix(p.suffix + ".bak")
        if not b.exists():
            shutil.copy2(p, b)
        return b

    def verify(p, b):
        try:
            py_compile.compile(str(p), doraise=True)
            return True
        except py_compile.PyCompileError as e:
            print("  SYNTAX ERROR, restoring backup:", e)
            shutil.copy2(b, p)
            return False

    if PIPE.exists():
        src = PIPE.read_text(encoding="utf-8-sig")
        if f"from {MOD} import" in src or "from llm_chain import" in src:
            print("pipeline.py: already patched")
        else:
            b = backup(PIPE)
            node = next((n for n in ast.parse(src).body
                         if isinstance(n, ast.FunctionDef) and n.name == "call_llm"), None)
            if node is None:
                print("pipeline.py: top-level call_llm not found, nothing changed")
            else:
                lines = src.splitlines(keepends=True)
                if not lines[node.end_lineno - 1].endswith("\n"):
                    lines[node.end_lineno - 1] += "\n"
                lines.insert(node.end_lineno, WRAPPER)
                i = node.lineno - 1
                lines[i] = lines[i].replace("def call_llm(", "def call_llm_old(", 1)
                PIPE.write_text("".join(lines).replace(OLD, NEW), encoding="utf-8")
                if verify(PIPE, b):
                    print("pipeline.py: call_llm now routes through", MOD, "; Groq model updated")
    else:
        print("pipeline.py not found")

    if not VIS.exists():
        print("visuals.py not found")
        return
    src = VIS.read_text(encoding="utf-8-sig")
    b = backup(VIS)
    lines = src.splitlines(keepends=True)
    hits = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            nm = n.name.lower()
            if "pollinations" in nm or "imagen" in nm or ("gemini" in nm and "image" in nm):
                first = n.body[0]
                if first.lineno == n.lineno:
                    print(f"  skipped one-liner {n.name}")
                    continue
                if "DISABLED_FREE_TIER" in lines[first.lineno - 1]:
                    continue
                hits.append((first.lineno - 1, " " * first.col_offset, n.name))
    for idx, indent, name in sorted(hits, reverse=True):
        lines.insert(idx, f'{indent}raise RuntimeError("DISABLED_FREE_TIER: {name}")\n')
    VIS.write_text("".join(lines).replace(OLD, NEW), encoding="utf-8")
    if verify(VIS, b):
        print("visuals.py disabled:", [h[2] for h in hits] or "NOTHING MATCHED (paste visuals.py to an AI to adapt)")


# =============================================================================
# 8. SELFTEST + CLI
# =============================================================================
FREE_KEYS = [
    ("GEMINI_API_KEY", "Google Gemini: the main text AI (free, no card)", "https://aistudio.google.com/apikey"),
    ("GROQ_API_KEY", "Groq: very fast backup text AI (free, no card)", "https://console.groq.com/keys"),
    ("CEREBRAS_API_KEY", "Cerebras: another free backup text AI", "https://cloud.cerebras.ai"),
    ("OPENROUTER_API_KEY", "OpenRouter: free models backup", "https://openrouter.ai/keys"),
    ("PEXELS_API_KEY", "Pexels: free stock-photo backup for images", "https://www.pexels.com/api/"),
    ("HF_TOKEN", "Hugging Face: extra free image/video access", "https://huggingface.co/settings/tokens"),
]


def _ffmpeg_hint():
    return {"win32": "winget install Gyan.FFmpeg   (then close and reopen the terminal)",
            "darwin": "brew install ffmpeg"}.get(sys.platform, "sudo apt install ffmpeg")


def selftest():
    import importlib.util as iu
    ok = True
    print("=== AutoTube check ===")
    have_ff = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    print("ffmpeg        :", "OK" if have_ff else f"MISSING -> run: {_ffmpeg_hint()}")
    ok &= have_ff
    for mod, pkg in (("requests", "requests"), ("edge_tts", "edge-tts"), ("PIL", "pillow"), ("numpy", "numpy"),
                     ("dotenv", "python-dotenv")):
        has = iu.find_spec(mod) is not None
        print(f"{pkg:14}:", "OK" if has else f"MISSING -> pip install {pkg}   (or run: python {Path(__file__).name} setup)")
        ok &= has or mod in ("numpy", "dotenv")
    sl = [x for x in _slots() if x["provider"] != "pollinations"]
    print("Text AI keys  :", sorted({x["provider"] for x in sl}) if sl else
          f"NONE -> get one free key: run  python {Path(__file__).name} setup")
    print("Voice         : edge-tts (free, no key)")
    print("Images        : Pollinations + AI Horde need no key;",
          "extra keys found" if any(os.getenv(k) for k in ("CF_API_TOKEN", "TOGETHER_API_KEY", "HF_TOKEN", "PEXELS_API_KEY", "PIXABAY_API_KEY"))
          else "add Pexels/Hugging Face keys later for more reliability")
    print("Facts         : Wikipedia (free, no key)")
    if sl or [x for x in _slots()]:
        try:
            print("AI test       :", call_llm("Reply with the single word: ready")[:40])
        except Exception as e:
            print("AI test       : failed ->", str(e)[:150])
            ok = False
    else:
        ok = False
    name = Path(__file__).name
    print(f"\nREADY. Start with:  python {name}" if ok else
          f"\nFix the items marked MISSING/NONE above, then check again with:  python {name} selftest")
    return ok


def setup_wizard():
    """Installs missing packages, checks ffmpeg, and walks you through free keys, saving them to .env."""
    import importlib.util as iu
    print("=== AutoTube free setup (takes ~2 minutes; press Enter to skip any key) ===\n")
    need = {"requests": "requests", "dotenv": "python-dotenv", "edge_tts": "edge-tts", "PIL": "pillow", "numpy": "numpy"}
    missing = [pkg for mod, pkg in need.items() if iu.find_spec(mod) is None]
    if missing:
        print("Installing:", ", ".join(missing))
        if subprocess.call([sys.executable, "-m", "pip", "install", "-q", *missing]) != 0:
            print("\n!! Automatic install failed (some Linux systems block it). Run these once, then re-run setup:\n"
                  "   python3 -m venv venv && source venv/bin/activate   (Windows: venv\\Scripts\\activate)\n"
                  f"   pip install {' '.join(missing)}\n")
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print(f"\n!! ffmpeg is not installed. Run this once: {_ffmpeg_hint()}\n")
    envp = HERE / ".env"
    cur = {}
    if envp.exists():
        for ln in envp.read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                cur[k.strip()] = v.strip()
    print("You only NEED one text-AI key. Everything else is optional and free.")
    for var, label, url in FREE_KEYS:
        if cur.get(var):
            print(f"\n{var}: already set")
            continue
        print(f"\n{label}\n  1) open {url}  2) sign in  3) create a key  4) paste it here")
        v = input("  key (Enter to skip): ").strip().strip('"').strip("'")
        if v:
            cur[var] = v
    envp.write_text("".join(f"{k}={v}\n" for k, v in cur.items()), encoding="utf-8")
    os.environ.update(cur)                      # use the new keys right away in this run
    print(f"\nSaved to {envp}  (keep this file private; never share it)\n")
    return selftest()


def guided():
    """Double-click friendly: no arguments -> setup if needed, then ask for a topic and make a Short."""
    if not [x for x in _slots() if x["provider"] != "pollinations"]:
        setup_wizard()
        if not _slots():
            return
    topic = input("\nTopic for your Short (e.g. Why octopuses have three hearts): ").strip()
    if not topic:
        return
    secs = (input("Length in seconds, 10-40 [30]: ").strip() or "30")
    make_video(topic, fmt="9:16", style="shorts_viral", seconds=int(secs) if secs.isdigit() else 30)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="AutoTube all-in-one")
    sub = ap.add_subparsers(dest="cmd", required=False)
    m = sub.add_parser("make", help="long video (minutes)")
    m.add_argument("topic")
    m.add_argument("--minutes", type=float, default=4)
    m.add_argument("--format", default="16:9", choices=list(FORMATS))
    m.add_argument("--style", default="zackd_3d", choices=list(STYLE_PRESETS))
    m.add_argument("--out", default="output")
    m.add_argument("--no-facts", action="store_true")
    sh = sub.add_parser("short", help="10-40 s retention-engineered vertical short")
    sh.add_argument("topic")
    sh.add_argument("--seconds", type=int, default=30)
    sh.add_argument("--out", default="output")
    sh.add_argument("--no-facts", action="store_true")
    sub.add_parser("patch")
    sub.add_parser("selftest")
    sub.add_parser("setup", help="guided free setup (installs packages, saves keys to .env)")
    a = ap.parse_args()
    if a.cmd == "make":
        make_video(a.topic, a.minutes, a.format, a.style, a.out, use_facts=not a.no_facts)
    elif a.cmd == "short":
        make_video(a.topic, fmt="9:16", style="shorts_viral", out_root=a.out, use_facts=not a.no_facts,
                   seconds=a.seconds)
    elif a.cmd == "patch":
        patch_project()
    elif a.cmd == "setup":
        setup_wizard()
    elif a.cmd == "selftest":
        selftest()
    else:
        guided()
