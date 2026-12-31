import os, sys, json, requests
from dotenv import load_dotenv
load_dotenv(r"C:\Users\Vansh\AutoTube\.env")
key = os.getenv("GEMINI_API_KEY")
if not key: print("NO GEMINI_API_KEY"); sys.exit(1)

candidates = [
    "gemini-2.0-flash","gemini-2.0-flash-001","gemini-2.0-flash-lite","gemini-2.0-flash-lite-001",
    "gemini-2.5-flash","gemini-2.5-flash-lite",
    "gemini-1.5-flash","gemini-1.5-flash-8b","gemini-1.5-flash-latest","gemini-1.5-pro",
]
working = []
for m in candidates:
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={"contents":[{"role":"user","parts":[{"text":"Reply: OK"}]}],
                  "generationConfig":{"maxOutputTokens":5,"temperature":0}},
            timeout=20)
        if r.status_code == 200:
            try: txt = "".join(p.get("text","") for p in r.json()["candidates"][0]["content"]["parts"]).strip()
            except Exception: txt = "<empty>"
            print(f"  OK   {m:<28} -> {txt!r}")
            working.append(m)
        else:
            try:
                e = r.json().get("error", {}); print(f"  {e.get('code','?')}  {m:<28} {e.get('message','')[:70]}")
            except Exception: print(f"  {r.status_code}  {m:<28}")
    except Exception as e:
        print(f"  EXC  {m:<28} {e}")

print(f"WORKING_MODELS={json.dumps(working)}")
