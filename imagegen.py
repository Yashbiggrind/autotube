import os, json, base64, time
import urllib.request, urllib.error

MODEL = "@cf/black-forest-labs/flux-1-schnell"


def generate(prompt, path, seed, width=768, height=1344):
    acc = os.environ.get("CF_ACCOUNT_ID", "").strip()
    tok = os.environ.get("CF_API_TOKEN", "").strip()
    if not acc or not tok:
        raise RuntimeError(
            "No image provider set up. Set CF_ACCOUNT_ID and CF_API_TOKEN (Cloudflare Workers AI), "
            "or run with --prompts-only and put your own pictures in .\\my_shots")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/{MODEL}"
    base = {"prompt": prompt[:2000], "steps": 4}
    bodies = [dict(base, width=width, height=height), base, {"prompt": prompt[:2000]}]
    last = None
    for body in bodies:
        for n in range(3):
            try:
                req = urllib.request.Request(
                    url, data=json.dumps(body).encode("utf-8"),
                    headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json",
                             "User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    raw = r.read()
                    ctype = r.headers.get("Content-Type", "")
                if ctype.startswith("image/"):
                    data = raw
                else:
                    j = json.loads(raw)
                    img = (j.get("result") or {}).get("image") or j.get("image")
                    if not img:
                        raise ValueError("no image in response: " + str(j)[:300])
                    data = base64.b64decode(img)
                if len(data) < 5000:
                    raise ValueError("image too small")
                with open(path, "wb") as f:
                    f.write(data)
                return
            except urllib.error.HTTPError as e:
                msg = e.read()[:300]
                last = f"HTTP {e.code} {msg}"
                if e.code in (401, 403):
                    raise RuntimeError(f"Cloudflare refused the token/account ({last}). "
                                       "Check CF_ACCOUNT_ID and that the token has Workers AI permission.")
                if e.code == 400:
                    break
                time.sleep(8 * (n + 1) if e.code == 429 else 3 * (n + 1))
            except Exception as ex:
                last = ex
                time.sleep(3 * (n + 1))
    raise RuntimeError(f"image generation failed: {last}")

