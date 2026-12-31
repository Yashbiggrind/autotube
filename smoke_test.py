import os, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
    sys.exit("FFmpeg is not on PATH. Run: winget install Gyan.FFmpeg  then open a NEW PowerShell window.")

from engine import sfx
from engine.scenes import normalize_scene, render_video

SB = [
    {"narration": "What happens if you hold your breath?", "template": "character_talk", "camera": "push_in",
     "params": {"expression": "shocked", "gesture": "hands_head", "bg": "room", "props": ["lungs", "clock"]},
     "chips": [{"text": "HOLD BREATH", "kind": "warn"}]},
    {"narration": "Your lungs are full, but your heart starts racing.", "template": "xray_body", "camera": "sway",
     "params": {"breath": "strain", "bpm": 70, "bpm_end": 130,
                "labels": [{"text": "LUNGS FULL", "target": "lungs"}, {"text": "HEART", "target": "heart"}]},
     "chips": [{"text": "CO2", "kind": "bad", "trend": "up"}]},
    {"narration": "Carbon dioxide builds up in your blood.", "template": "bloodstream", "camera": "pull_out",
     "params": {"color": "red", "co2_rise": True, "speed": 1.2},
     "chips": [{"text": "OXYGEN", "kind": "good", "trend": "down"}]},
    {"narration": "Never try this underwater. Would you last two minutes?", "template": "character_talk",
     "camera": "shake", "params": {"expression": "strained", "gesture": "point_up", "bg": "water",
                                   "props": ["warning", "bubble"]},
     "chips": [{"text": "NEVER DO THIS", "kind": "bad"}]},
]

scale = float(os.getenv("RENDER_SCALE", "0.5"))
n = len(SB)
scenes = [normalize_scene(s, i, n) for i, s in enumerate(SB)]
out = ROOT / "output"
out.mkdir(exist_ok=True)
silent, wav, final = out / "smoke_silent.mp4", out / "smoke.wav", out / "smoke_test.mp4"

t0 = time.time()
print(f"Rendering {n} scenes at scale {scale} ...")
events = render_video(scenes, [3.0] * n, [2.6] * n, silent, scale=scale, fps=30)
sfx.mix(events, [], 3.0 * n, wav)
subprocess.run(["ffmpeg", "-y", "-i", str(silent), "-i", str(wav), "-c:v", "copy", "-c:a", "aac",
                "-shortest", str(final)], check=True, capture_output=True)
print(f"OK  ->  {final}   ({time.time() - t0:.0f}s)")
if os.name == "nt":
    os.startfile(final)