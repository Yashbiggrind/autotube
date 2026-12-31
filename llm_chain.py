"""
llm_chain.py - rate-limit-proof LLM router for AutoTube.

Drop-in compatible: call_llm(), call_llm_json(), extract_json() keep their signatures.
New: call_llm_long() / write_long_script() for 3-5+ minute scripts.

How it avoids limits
  1. Many providers (only those with a key in .env are used).
  2. Several API keys per provider (comma-separated in the env var).
  3. Several models per provider (each model has its own quota).
  4. Every (provider, key, model) is its own "slot" with its own cooldown.
  5. Retry-After headers are honoured; if every slot is cooling, it waits for the
     soonest one instead of failing.

.env example
  GEMINI_API_KEY=key1,key2          # several keys = several quotas
  GROQ_API_KEY=...
  CEREBRAS_API_KEY=...
  MISTRAL_API_KEY=...
  OPENROUTER_API_KEY=...
  GITHUB_TOKEN=...                  # GitHub Models (free tier)
  NVIDIA_API_KEY=...                # build.nvidia.com free credits
  LLM_ORDER=gemini,cerebras,groq,mistral,github,nvidia,openrouter
  GROQ_MODELS=openai/gpt-oss-120b,llama-3.3-70b-versatile   # override any list
"""
import json, os, re, time, random
from pathlib import Path

import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

COOLDOWN_FILE = Path(os.getenv("LLM_COOLDOWN_FILE",
                               Path(__file__).resolve().parent / ".llm_cooldown.json"))
TIMEOUT = int(os.getenv("LLM_TIMEOUT", "120"))
ROUNDS = int(os.getenv("LLM_ROUNDS", "3"))           # full passes before giving up
MAX_WAIT = int(os.getenv("LLM_MAX_WAIT", "90"))      # max seconds to sleep for a cooling slot
DAY = 24 * 3600

# --------------------------------------------------------------------------
# Provider registry. Model names change often: verify in each dashboard, or
# override with <NAME>_MODELS in .env without touching code.
# --------------------------------------------------------------------------
PROVIDER_SPECS = {
    "gemini": dict(kind="gemini", keys=["GEMINI_API_KEY", "GOOGLE_API_KEY"],
                   url="https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                   models=["gemini-2.5-flash", "gemini-2.5-flash-lite"]),
    "cerebras": dict(kind="openai", keys=["CEREBRAS_API_KEY"],
                     url="https://api.cerebras.ai/v1/chat/completions",
                     models=["gpt-oss-120b", "llama-3.3-70b"]),
    "groq": dict(kind="openai", keys=["GROQ_API_KEY"],
                 url="https://api.groq.com/openai/v1/chat/completions",
                 models=["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "openai/gpt-oss-20b"]),
    "mistral": dict(kind="openai", keys=["MISTRAL_API_KEY"],
                    url="https://api.mistral.ai/v1/chat/completions",
                    models=["mistral-small-latest", "open-mistral-nemo"]),
    "github": dict(kind="openai", keys=["GITHUB_TOKEN", "GITHUB_MODELS_TOKEN"],
                   url="https://models.github.ai/inference/chat/completions",
                   models=["openai/gpt-4.1-mini", "openai/gpt-4o-mini"]),
    "nvidia": dict(kind="openai", keys=["NVIDIA_API_KEY"],
                   url="https://integrate.api.nvidia.com/v1/chat/completions",
                   models=["meta/llama-3.3-70b-instruct"]),
    "openrouter": dict(kind="openai", keys=["OPENROUTER_API_KEY"],
                       url="https://openrouter.ai/api/v1/chat/completions",
                       models=["openrouter/free"],
                       extra_headers={"X-Title": "AutoTube"}),
}
DEFAULT_ORDER = "gemini,cerebras,groq,mistral,github,nvidia,openrouter"


class ProviderError(Exception):
    def __init__(self, msg, status=None, retry_after=None):
        super().__init__(msg)
        self.status = status
        self.retry_after = retry_after


# ------------------------------ cooldown store ------------------------------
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


# ------------------------------ slots ------------------------------
def _keys_for(spec):
    out = []
    for env in spec["keys"]:
        v = os.getenv(env)
        if v:
            out += [k.strip() for k in v.split(",") if k.strip()]
    return out


def _slots():
    order = [p.strip() for p in os.getenv("LLM_ORDER", DEFAULT_ORDER).split(",")]
    slots = []
    for name in order:
        spec = PROVIDER_SPECS.get(name)
        if not spec:
            continue
        keys = _keys_for(spec)
        if not keys:
            continue
        env_models = os.getenv(f"{name.upper()}_MODELS") or os.getenv(f"{name.upper()}_MODEL")
        models = [m.strip() for m in env_models.split(",")] if env_models else spec["models"]
        # model-major order: try every key on model 1 before dropping to model 2
        for model in models:
            for ki, key in enumerate(keys):
                slots.append(dict(provider=name, spec=spec, key=key, model=model,
                                  key_scope=f"{name}|key{ki}",
                                  slot_scope=f"{name}|key{ki}|{model}"))
    return slots


def _cooldown_for(e):
    """Returns (seconds, scope) where scope is 'key' (whole key) or 'slot' (one model)."""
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


# ------------------------------ HTTP ------------------------------
def _post(url, headers, payload):
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise ProviderError(f"network: {e}")
    if r.status_code != 200:
        ra = None
        try:
            ra = float(r.headers.get("retry-after", ""))
        except ValueError:
            pass
        raise ProviderError(f"HTTP {r.status_code}: {r.text[:300]}", r.status_code, ra)
    return r.json()


def _sys(system, json_mode):
    s = system or ""
    if json_mode:
        s += "\nReturn ONLY valid JSON. No markdown fences, no commentary."
    return s.strip() or None


def _clean(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    return text.strip()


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
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)


def _call_openai(slot, prompt, system, json_mode, temperature, max_tokens):
    msgs = []
    s = _sys(system, json_mode)
    if s:
        msgs.append({"role": "system", "content": s})
    msgs.append({"role": "user", "content": prompt})
    headers = {"Authorization": f"Bearer {slot['key']}", "Content-Type": "application/json"}
    headers.update(slot["spec"].get("extra_headers", {}))
    data = _post(slot["spec"]["url"], headers,
                 {"model": slot["model"], "messages": msgs,
                  "temperature": temperature, "max_tokens": max_tokens})
    return data["choices"][0]["message"].get("content") or ""


CALLERS = {"gemini": _call_gemini, "openai": _call_openai}


# ------------------------------ JSON helper ------------------------------
def extract_json(text):
    t = _clean(text)
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I).strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    m = re.search(r"(\{.*\}|\[.*\])", t, re.S)
    if not m:
        raise ValueError("no JSON found in model output")
    return json.loads(m.group(1))


# ------------------------------ core loop ------------------------------
def _run(prompt, system, json_mode, validate=None, temperature=0.8, max_tokens=8192):
    slots = _slots()
    if not slots:
        raise RuntimeError("No LLM API keys found. Add at least one of GEMINI_API_KEY, "
                           "GROQ_API_KEY, CEREBRAS_API_KEY, MISTRAL_API_KEY, GITHUB_TOKEN, "
                           "NVIDIA_API_KEY, OPENROUTER_API_KEY to .env")
    errors = []
    for rnd in range(ROUNDS):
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
                text = _clean(CALLERS[s["spec"]["kind"]](s, prompt, system, json_mode,
                                                         temperature, max_tokens))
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
            except Exception as e:  # bad JSON, odd response shape
                _cool(s["slot_scope"], 15)
                print(f"[llm] {label} bad output ({str(e)[:90]}) -> next slot")
                errors.append(f"{label}: {e}")
    raise RuntimeError("All LLM providers failed:\n" + "\n".join(errors[-12:]))


# ------------------------------ public API ------------------------------
def call_llm(prompt, *args, **kwargs):
    system = args[0] if args else (kwargs.get("system") or kwargs.get("system_prompt"))
    json_mode = bool(kwargs.get("json_mode") or kwargs.get("expect_json"))
    return _run(prompt, system, json_mode,
                validate=extract_json if json_mode else None,
                temperature=kwargs.get("temperature", 0.8),
                max_tokens=kwargs.get("max_tokens", 8192))


def call_llm_json(prompt, system=None, **kw):
    return extract_json(_run(prompt, system, True, validate=extract_json,
                             temperature=kw.get("temperature", 0.7),
                             max_tokens=kw.get("max_tokens", 8192)))


def write_long_script(topic, minutes=4, wpm=150, system=None,
                      style="engaging, cinematic documentary narration with a strong hook"):
    """
    Builds a script long enough for `minutes` of narration by writing an outline and then
    one section per call. Short single-call scripts are the #1 reason videos come out
    under 3 minutes. 150 wpm is a typical edge-tts pace; lower wpm if your voice is slower.
    Returns {"title", "hook", "sections": [{"heading", "text"}], "script", "words", "est_minutes"}.
    """
    target = int(minutes * wpm)
    n = max(6, int(minutes * 2))
    outline = call_llm_json(
        f"Topic: {topic}\nPlan a {minutes}-minute video in a {style} style.\n"
        f"Return JSON: {{\"title\": str, \"hook\": str, \"sections\": "
        f"[{{\"heading\": str, \"points\": [str]}}]}} with exactly {n} sections. "
        f"The first section is the hook, the last is a payoff plus a call to action.",
        system)
    secs = outline["sections"][:n]
    per = target // len(secs)
    out, prev = [], ""
    for i, sec in enumerate(secs):
        txt = call_llm(
            f"Video title: {outline.get('title', topic)}\nSection {i + 1}/{len(secs)}: "
            f"{sec['heading']}\nKey points: {sec.get('points')}\n"
            f"Previous section ended with: {prev[-300:] or '(start of video)'}\n\n"
            f"Write ONLY the spoken narration for this section, about {per} words "
            f"(minimum {int(per * 0.9)}). Style: {style}. No headings, no stage directions, "
            f"no emojis, no repetition of earlier sections.", system)
        out.append({"heading": sec["heading"], "text": txt.strip()})
        prev = txt
    words = sum(len(s["text"].split()) for s in out)
    # one top-up pass if we are more than 12% short
    if words < target * 0.88:
        short = sorted(range(len(out)), key=lambda i: len(out[i]["text"].split()))[:3]
        for i in short:
            more = call_llm(
                f"Extend this narration with {int((target - words) / len(short))} more words of "
                f"fresh detail, examples and storytelling. Return the FULL revised narration only.\n\n"
                f"{out[i]['text']}", system)
            out[i]["text"] = more.strip()
        words = sum(len(s["text"].split()) for s in out)
    return {"title": outline.get("title", topic), "hook": outline.get("hook", ""),
            "sections": out, "script": "\n\n".join(s["text"] for s in out),
            "words": words, "est_minutes": round(words / wpm, 1)}


call_llm_long = write_long_script
