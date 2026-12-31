import os, json, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAILY = os.path.join(ROOT, "daily")
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from dotenv import load_dotenv
load_dotenv(os.path.join(ROOT, ".env"))

WINDOWS = [(0.15, 2.95), (3.15, 5.90), (6.15, 9.75), (10.15, 12.90), (13.10, 14.80)]

FALLBACK = {
    "id": "petrol-engine-four-stroke",
    "template_id": "engine-four-stroke",
    "title": "How a Petrol Engine Works in 15s",
    "duration": 15,
    "fps": 30,
    "resolution": [1080, 1920],
    "voice": "en-US-ChristopherNeural",
    "lines": [
        {"start": 0.15, "end": 2.95, "text": "Ever wondered how fuel becomes motion?"},
        {"start": 3.15, "end": 5.90, "text": "Air and fuel enter, then piston compresses."},
        {"start": 6.15, "end": 9.75, "text": "A spark ignites it, pushing the piston down."},
        {"start": 10.15, "end": 12.90, "text": "Exhaust escapes, the cycle repeats."},
        {"start": 13.10, "end": 14.80, "text": "That's how fuel becomes motion!"}
    ],
    "sfx": [
        {"t": 0.45, "type": "whoosh"},
        {"t": 3.20, "type": "intake"},
        {"t": 6.35, "type": "spark"},
        {"t": 6.60, "type": "power"},
        {"t": 10.20, "type": "exhaust"},
        {"t": 13.10, "type": "whoosh"}
    ]
}

def soft_clean(txt, budget):
    txt = " ".join(str(txt).strip().split())
    if len(txt) <= budget:
        return txt
    # Remove optional filler words first
    fillers = ["actually", "really", "very", "simply", "just", "then"]
    words = txt.split()
    for f in fillers:
        if len(" ".join(words)) <= budget:
            break
        words = [w for w in words if w.lower().strip(".,;:!?") != f]
    txt = " ".join(words)
    if len(txt) <= budget:
        return txt
    # Allow slight overflow (+18%) because make_audio fits audio via atempo
    hard_budget = int(budget * 1.18)
    if len(txt) <= hard_budget:
        return txt
    # Drop trailing words only if it ends cleanly with punctuation
    while words and len(" ".join(words)) > hard_budget:
        words.pop()
    txt = " ".join(words).rstrip(".,;:-")
    if not txt.endswith((".", "?", "!")):
        txt += "."
    return txt

def validate_spec(spec):
    if not isinstance(spec, dict):
        raise ValueError("spec not dict")
    lines = spec.get("lines", [])
    if len(lines) != 5:
        raise ValueError(f"expected 5 lines, got {len(lines)}")
    for (s, e), ln in zip(WINDOWS, lines):
        ln["start"] = s
        ln["end"] = e
        budget = max(18, int((e - s) * 14.2))
        ln["text"] = soft_clean(ln.get("text", ""), budget)
    spec["duration"] = 15
    spec["fps"] = 30
    spec["resolution"] = [1080, 1920]
    spec.setdefault("voice", "en-US-ChristopherNeural")
    spec.setdefault("sfx", FALLBACK["sfx"])
    spec.setdefault("id", "daily-short")
    spec.setdefault("template_id", "engine-four-stroke")
    spec.setdefault("title", "Daily 3D Short"[:90])
    return spec

def generate_spec(topic, template_id="engine-four-stroke"):
    prompt = (
        f'Return ONLY valid JSON for a 15-second vertical 9:16 3D explainer short about: "{topic}".\n'
        'Each line MUST be a complete grammatical English sentence under the char limits.\n'
        'Structure exactly:\n'
        '{"id":"slug","title":"catchy title under 70 chars","lines":['
        '{"start":0.15,"end":2.95,"text":"hook sentence (<=36 chars)"},'
        '{"start":3.15,"end":5.90,"text":"step 1 sentence (<=36 chars)"},'
        '{"start":6.15,"end":9.75,"text":"key mechanism sentence (<=50 chars)"},'
        '{"start":10.15,"end":12.90,"text":"result sentence (<=36 chars)"},'
        '{"start":13.10,"end":14.80,"text":"payoff sentence (<=20 chars)"}],'
        '"sfx":[{"t":0.45,"type":"whoosh"},{"t":3.20,"type":"intake"},{"t":6.35,"type":"spark"},'
        '{"t":6.60,"type":"power"},{"t":10.20,"type":"exhaust"},{"t":13.10,"type":"whoosh"}]}'
    )
    try:
        import llm_chain
        data = llm_chain.call_llm_json(prompt)
        if isinstance(data, list):
            data = data[0]
        spec = validate_spec(data)
        spec["template_id"] = template_id
        return spec
    except Exception as e:
        print("LLM_SPEC_FALLBACK:", e)
        spec = validate_spec(dict(FALLBACK))
        spec["template_id"] = template_id
        return spec

def main():
    topic = " ".join(sys.argv[1:]).strip() if len(sys.argv) > 1 else ""
    template_id = "engine-four-stroke"
    if topic:
        spec = generate_spec(topic, template_id)
    else:
        spec = validate_spec(dict(FALLBACK))
        spec["template_id"] = template_id

    out_path = os.path.join(DAILY, "job_spec.json")
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(spec, f, indent=2, ensure_ascii=False)
    print("SPEC_WRITTEN:", out_path)
    print("TEMPLATE_ID:", spec.get("template_id"))
    print("TITLE:", spec["title"])
    for i, ln in enumerate(spec["lines"], 1):
        print(f"LINE {i} [{ln['start']:.2f}-{ln['end']:.2f}] ({len(ln['text'])} chars): {ln['text']}")

if __name__ == "__main__":
    main()
