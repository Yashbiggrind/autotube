"""AutoTube viral overrides (loaded by pipeline.py).

1. call_llm: fails over Gemini -> Groq -> OpenRouter instead of looping on 503.
2. build_prompt / FORMATS: Shorts-optimised writing rules (hook, escalation, loop ending).
"""
import json
import os
import re
import time

import requests

FORMATS = [
    "Countdown timeline: what happens minute by minute, hour by hour or day by day",
    "Worst-case escalation: it starts harmless and gets stranger every scene",
    "Myth vs fact: one common belief that is wrong, with the real reason",
    "Follow one thing through the body or a system, step by step, to a surprising ending",
    "The surprising reason behind something everyone sees but nobody explains",
    "Before vs after: what changes, and the one detail people miss",
]


def log(*a):
    print("[autotube]", *a, flush=True)


def _parse_json(txt):
    txt = (txt or "").strip()
    txt = re.sub(r"^```(?:json)?|```$", "", txt, flags=re.M).strip()
    a, b = txt.find("{"), txt.rfind("}")
    if a != -1 and b > a:
        txt = txt[a:b + 1]
    return json.loads(txt)


def _gemini(prompt):
    from google import genai
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    r = client.models.generate_content(
        model=os.getenv("GEMINI_MODEL", "gemini-flash-latest"), contents=prompt,
        config={"response_mime_type": "application/json", "temperature": 0.9})
    return r.text


def _openai_compat(url, key, model, prompt, json_mode=True):
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    body = {"model": model, "temperature": 0.9, "max_tokens": int(os.getenv("LLM_MAX_TOKENS", "8000")),
            "messages": [{"role": "system", "content": "You output only valid JSON. No markdown."},
                         {"role": "user", "content": prompt}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = requests.post(url, headers=headers, json=body, timeout=90)
    if r.status_code == 400 and json_mode:
        body.pop("response_format", None)
        r = requests.post(url, headers=headers, json=body, timeout=90)
    if r.status_code != 200:
        raise RuntimeError("HTTP %s: %s" % (r.status_code, r.text[:160]))
    return r.json()["choices"][0]["message"]["content"]


def _groq(prompt):
    return _openai_compat("https://api.groq.com/openai/v1/chat/completions", os.environ["GROQ_API_KEY"],
                          os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), prompt)


def _openrouter(prompt):
    return _openai_compat("https://openrouter.ai/api/v1/chat/completions", os.environ["OPENROUTER_API_KEY"],
                          os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
                          prompt, json_mode=False)


PROVIDERS = {
    "gemini": (_gemini, "GEMINI_API_KEY"),
    "groq": (_groq, "GROQ_API_KEY"),
    "openrouter": (_openrouter, "OPENROUTER_API_KEY"),
}


def call_llm(prompt):
    order = [x.strip().lower() for x in os.getenv("PIPELINE_LLM_ORDER", "gemini,groq,openrouter").split(",") if x.strip()]
    errors = []
    for name in order:
        spec = PROVIDERS.get(name)
        if not spec:
            continue
        fn, key = spec
        if not os.getenv(key):
            continue
        for attempt in range(2):
            try:
                plan = _parse_json(fn(prompt))
                if not isinstance(plan, dict):
                    raise ValueError("not a JSON object")
                log("LLM ok via " + name)
                return plan
            except Exception as ex:
                msg = str(ex)[:160].replace("\n", " ")
                errors.append(name + ": " + msg)
                log("LLM %s attempt %d failed: %s" % (name, attempt + 1, msg))
                if attempt == 0:
                    time.sleep(4)
    if not errors:
        raise RuntimeError("no LLM API key found in .env (need GEMINI_API_KEY, GROQ_API_KEY or OPENROUTER_API_KEY)")
    raise RuntimeError("all LLM providers failed: " + " | ".join(errors[-4:]))


TEMPLATE = """You are the writer AND director of a vertical YouTube Short (28 to 38 seconds) built to be watched to the end and replayed. Niche: @@NICHE@@.
Style: fast, punchy, fully animated 3D-cartoon explainer (clay-style character + x-ray / inside-the-body / data scenes).

@@SOURCE@@

ALREADY COVERED RECENTLY (do not repeat or rephrase):
@@RECENT@@

TODAY'S FORMAT: @@FORMAT@@

TASK: @@TASK@@

RETENTION RULES (this decides whether the video works)
- Scene 1 is the HOOK: 12 words max, spoken in the first 2 seconds. It must open a curiosity gap or show stakes: a bold specific claim, a surprising number, or a direct "what happens if" question. Never begin with "Did you know", "Today", "Hey", "Welcome" or "In this video".
- Escalate. Every scene reveals something bigger, stranger or more specific than the one before. Put the biggest surprise in the second-to-last scene. Do not give the answer away in scene 1.
- One idea per scene, 14 words max per scene. The visual changes every scene (a pattern interrupt every 3 to 5 seconds).
- Use concrete numbers, times and body parts instead of vague words ("after 11 minutes", not "soon").
- Last scene: a short payoff line that echoes the opening words so the video loops cleanly, then ONE question that invites a comment. 2 short sentences max.
- 6 to 8 scenes. Total narration 70 to 95 words, never more than 100.
- title: 60 characters max, main keyword first, curious but TRUE (never promise something the video does not deliver). description: 2 sentences with search keywords. 4 to 6 tags.

ACCURACY AND SAFETY
- Use ONLY facts in the candidate text plus well-established general knowledge. Never invent statistics, quotes, names or dates. If a number varies a lot between people, say "roughly" or give a range.
- Educational "what happens if..." science / body / tech / history explainers are fine. NEVER give medical, financial or legal advice and never encourage anything risky; if the topic is risky, say clearly NOT to try it. Skip tragedies, graphic violence, politics and real named people.
- Plain spoken English, no emojis or markdown in narration.

DIRECTOR RULES
templates: character_talk {expression,gesture,bg,props}, xray_body {breath,bpm,bpm_end,labels}, bloodstream {color,co2_rise,speed}, big_stat {value,label,ring,icon,theme}, graph {title,trend,y_label,x_label,danger_line,theme}, timer {end_seconds,label,theme}, icon_hero {icon,text,theme}
camera: push_in|pull_out|pan_left|pan_right|sway|shake
icons: heart drop lungs clock warning bolt brain check cross arrow_up arrow_down star bubble wave
Scene 1 and the last scene are character_talk. Use at least 4 DIFFERENT templates. Never use the same camera in two scenes in a row.
chips are short on-screen labels (2 to 3 words, caps) that repeat the key word of that scene.

Return ONLY JSON:
{"chosen_index": 0, "topic": "...", "title": "...", "description": "...", "tags": ["..."], "scenes": [{"narration":"...","template":"character_talk","camera":"push_in","params":{},"chips":[]}]}"""


def build_prompt(cands, history, fmt, forced_topic=None):
    niche = os.getenv("NICHE", "science and body explainers: what happens if...")
    recent = "\n".join("- " + str(h.get("topic", "")) for h in history[-40:]) or "(none yet)"
    if forced_topic:
        source = "TOPIC (given by the channel owner, use it exactly): " + str(forced_topic)
        task = "Write the Short about that topic. Set chosen_index to 0."
    else:
        listing = "\n".join("%d. [%s] %s - %s" % (i, c["source"], c["title"], c["summary"]) for i, c in enumerate(cands))
        source = "TRENDING CANDIDATES (today):\n" + listing
        task = ("Pick the ONE candidate with the biggest curiosity pull for a general audience that still fits the niche. "
                "Reframe it as a 'what happens if' or 'why does' question people would actually search for, then write the Short.")
    return (TEMPLATE.replace("@@NICHE@@", niche).replace("@@SOURCE@@", source)
            .replace("@@RECENT@@", recent).replace("@@FORMAT@@", fmt).replace("@@TASK@@", task))