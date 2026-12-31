import os, requests
from dotenv import load_dotenv
load_dotenv(r"C:\Users\Vansh\AutoTube\.env")
k = os.getenv("PEXELS_API_KEY") or ""
print(f"key len={len(k)}  first4={k[:4]}  last4={k[-4:] if len(k)>=4 else ''}")
if not k: raise SystemExit
r = requests.get("https://api.pexels.com/videos/search",
                 headers={"Authorization": k},
                 params={"query":"ocean","per_page":1}, timeout=20)
print(f"status={r.status_code} body={r.text[:250]}")
