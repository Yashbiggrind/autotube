import os, json, re, sys, datetime, random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAILY = os.path.join(ROOT, "daily")
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(ROOT, ".env"))

TARGET_SECONDS = 30
FPS = 30

CURATED_TOPICS = [
    "What happens to your body in deep space?",
    "Why do we dream? The hidden science of sleep",
    "What if you fell into a black hole?",
    "The ocean's deepest secret scientists fear",
    "Why this ancient structure should not exist",
    "What happens if you stop sleeping for 7 days?",
    "The strangest thing ever found in the human body",
    "Why planes do not fall out of the sky",
    "What happens one second before you die?",
    "The hidden truth about how memories form",
    "Why this mysterious signal came from deep space",
    "What is actually inside a black hole?",
]

def clean_text(t):
    if not isinstance(t, str):
        return ""
    repl = {
        "\u00e2\u0080\u0099": "'", "\u00e2\u0080\u0098": "'",
        "\u00e2\u0080\u009c": '"', "\u00e2\u0080\u009d": '"',
        "\u00e2\u0080\u0093": "-", "\u00e2\u0080\u0094": "-",
        "\u00e2\u0080\u0091": "-", "\u00e2\u0080\u00a2": "-",
        "\u00c2 ": " ", "\u00c2": "",
        "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2011": "-", "\xa0": " ",
    }
    for k, v in repl.items():
        t = t.replace(k, v)
    t = re.sub(r"\s+", " ", t).strip()
    return t

def load_json(path, default):
    try:
        if os.path.exists(path):
            return json.load(open(path, encoding="utf-8-sig"))
    except Exception:
        pass
    return default

def load_history():
    hist = load_json(os.path.join(ROOT, "history.json"), [])
    return hist if isinstance(hist, list) else []

def _topic_text(item):
    if isinstance(item, str):
        return clean_text(item)
    if isinstance(item, dict):
        for key in ("topic", "title", "headline", "text", "name", "query"):
            v = item.get(key)
            if isinstance(v, str) and v.strip():
                return clean_text(v)
        for v in item.values():
            if isinstance(v, str) and v.strip():
                return clean_text(v)
    return ""

def pick_topic():
    try:
        import pipeline
        cands = pipeline.fetch_candidates()
        hist = load_history()
        used = {_topic_text(h).lower() for h in hist if _topic_text(h)}
        fresh = []
        for c in cands:
            t = _topic_text(c)
            if t and t.lower() not in used:
                fresh.append(t)
        if fresh:
            return random.choice(fresh[:8])
        for c in cands:
            t = _topic_text(c)
            if t:
                return t
    except Exception as e:
        print("TREND_FETCH_FALLBACK:", e)

    hist = load_history()
    used = {_topic_text(h).lower() for h in hist if _topic_text(h)}
    pool = [t for t in CURATED_TOPICS if t.lower() not in used]
    if not pool:
        pool = CURATED_TOPICS
    return random.choice(pool)

def choose_template(topic):
    topic = clean_text(topic).lower()
    reg = load_json(os.path.join(DAILY, "templates.json"), {"templates": []})
    tpls = reg.get("templates", [])
    best, best_score = None, 0
    for tpl in tpls:
        score = sum(1 for k in tpl.get("keywords", []) if k in topic)
        if score > best_score:
            best, best_score = tpl, score
    if best and best_score > 0:
        return best
    for tpl in tpls:
        if tpl["id"] == "generic-3d":
            return tpl
    return tpls[0]

def soft_clean(txt, max_chars=2000):
    return clean_text(txt)[:max_chars].strip()

def fallback_narration(topic):
    return (
        f"Here is something most people never realize about {topic}. "
        f"It sounds simple at first, but the truth is far stranger. "
        f"Scientists studied it for years and found a hidden mechanism driving everything. "
        f"At first, nothing seems unusual. Then the pattern emerges, and it changes how we understand the whole system. "
        f"But here is the twist nobody expected. The smallest detail controls the final result. "
        f"Once you see it, you cannot unsee it. And that is why this matters more than you think."
    )

def build_spec(topic, tpl):
    prompt = (
        f'Return ONLY valid JSON for a 30-second vertical 9:16 viral 3D explainer short about: "{topic}".\n'
        'The script must be extremely hookable, conversational, emotional, and curious like a top YouTube Short.\n'
        'Rules:\n'
        '- narration: continuous natural English script, 72 to 82 words, spoken in ~28-29 seconds.\n'
        '- Start with a shocking hook or question in first 3 seconds.\n'
        '- Include natural rhetorical beats, commas, ellipses, and a strong twist/payoff.\n'
        '- No stage directions, no emojis, no bullet lists, no speaker labels.\n'
        '- title under 70 chars, description with 3 hashtags.\n'
        '- sfx: 5 to 7 sound cue objects with t (0..29) and type from [whoosh,riser,impact,spark,exhaust,pop,ambient].\n'
        'Structure exactly:\n'
        '{"id":"slug","title":"...","description":"...","narration":"...","sfx":[{"t":0.5,"type":"whoosh"}]}'
    )
    try:
        import llm_chain
        data = llm_chain.call_llm_json(prompt)
        if isinstance(data, list):
            data = data[0]
        if not isinstance(data, dict) or not data.get("narration"):
            raise ValueError("invalid LLM JSON")
        narration = soft_clean(data.get("narration"))
        words = narration.split()
        if len(words) < 55:
            raise ValueError(f"narration too short: {len(words)} words")
        if len(words) > 95:
            narration = " ".join(words[:92])
        sfx = data.get("sfx")
        if not isinstance(sfx, list) or len(sfx) < 3:
            sfx = [
                {"t": 0.5, "type": "whoosh"},
                {"t": 3.0, "type": "riser"},
                {"t": 6.5, "type": "impact"},
                {"t": 14.0, "type": "spark"},
                {"t": 22.0, "type": "impact"},
                {"t": 28.5, "type": "whoosh"}
            ]
        return {
            "id": clean_text(data.get("id") or re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:50]),
            "template_id": tpl["id"],
            "title": clean_text(data.get("title") or topic)[:90],
            "description": clean_text(data.get("description") or (topic + " #shorts #science #explained")),
            "topic": clean_text(topic),
            "duration": TARGET_SECONDS,
            "fps": FPS,
            "resolution": [1080, 1920],
            "voice": "en-US-AndrewMultilingualNeural",
            "rate": "+4%",
            "pitch": "-2Hz",
            "narration": narration,
            "sfx": sfx,
            "created": datetime.datetime.now().isoformat(timespec="seconds")
        }
    except Exception as e:
        print("LLM_SPEC_FALLBACK:", e)
        narration = fallback_narration(topic)
        return {
            "id": re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:50] or "daily-short",
            "template_id": tpl["id"],
            "title": clean_text(topic)[:90],
            "description": clean_text(topic) + " #shorts #science #explained",
            "topic": clean_text(topic),
            "duration": TARGET_SECONDS,
            "fps": FPS,
            "resolution": [1080, 1920],
            "voice": "en-US-AndrewMultilingualNeural",
            "rate": "+4%",
            "pitch": "-2Hz",
            "narration": narration,
            "sfx": [
                {"t": 0.5, "type": "whoosh"},
                {"t": 3.0, "type": "riser"},
                {"t": 6.5, "type": "impact"},
                {"t": 14.0, "type": "spark"},
                {"t": 22.0, "type": "impact"},
                {"t": 28.5, "type": "whoosh"}
            ],
            "created": datetime.datetime.now().isoformat(timespec="seconds")
        }

def main():
    forced = " ".join(sys.argv[1:]).strip() if len(sys.argv) > 1 else ""
    topic = forced if forced else pick_topic()
    topic = clean_text(topic)
    tpl = choose_template(topic)
    print("TOPIC:", topic)
    print("TEMPLATE:", tpl["id"], flush=True)
    spec = build_spec(topic, tpl)
    out = os.path.join(DAILY, "job_spec.json")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(spec, f, indent=2, ensure_ascii=False)
    print("SPEC_WRITTEN:", out)
    print("TITLE:", spec["title"])
    print("WORDS:", len(spec["narration"].split()))
    print("NARRATION:", spec["narration"])

if __name__ == "__main__":
    main()
