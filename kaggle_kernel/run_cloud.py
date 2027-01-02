import os, re, glob, json, subprocess, shutil

WORK = "/kaggle/working"
TMP = "/kaggle/temp"
BLENDER_DIR = "/opt/blender53"
BLENDER_BIN = os.path.join(BLENDER_DIR, "blender")

os.makedirs(WORK, exist_ok=True)
os.makedirs(TMP, exist_ok=True)

# 1) Install Blender 5.3.1 Linux in /opt (ephemeral, not part of output)
if not os.path.exists(BLENDER_BIN):
    print("Installing libs + Blender 5.3.1...", flush=True)
    subprocess.run(
        "DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
        "apt-get install -y -qq libx11-6 libxi6 libxxf86vm1 libxfixes3 "
        "libxrender1 libgl1 libsm6 libxkbcommon0 libegl1 ffmpeg fonts-dejavu-core",
        shell=True, check=False
    )
    url = "https://download.blender.org/release/Blender5.3/blender-5.3.1-linux-x64.tar.xz"
    print("Downloading:", url, flush=True)
    subprocess.run(f"wget -q -O /tmp/b53.tar.xz '{url}'", shell=True, check=True)
    subprocess.run(
        f"mkdir -p {BLENDER_DIR} && tar -xf /tmp/b53.tar.xz -C {BLENDER_DIR} --strip-components=1",
        shell=True, check=True
    )
    subprocess.run(f"chmod +x {BLENDER_BIN}", shell=True, check=True)
    print("Blender ready.", flush=True)

def find_one(pattern, must=True):
    g = glob.glob(pattern, recursive=True)
    if g:
        return g[0]
    if must:
        raise RuntimeError(f"Missing: {pattern}")
    return None

SPEC = find_one("/kaggle/input/**/job_spec.json")
AUDIO = find_one("/kaggle/input/**/mix_final.wav")
CAPTIONS = find_one("/kaggle/input/**/captions.srt")
RENDER_SCRIPT = find_one("/kaggle/input/**/render_cloud.py", must=False)
if not RENDER_SCRIPT:
    RENDER_SCRIPT = find_one("/kaggle/input/**/scripts/render_cloud.py")
ENGINE_BLEND = find_one("/kaggle/input/**/engine.blend", must=False)

spec = json.load(open(SPEC, encoding="utf-8-sig"))
template = spec.get("template_id", "generic-3d")
duration = float(spec.get("duration", 30))
fps = int(spec.get("fps", 30))
total_frames = int(duration * fps)

print("SPEC:", SPEC, flush=True)
print("TEMPLATE:", template, "FRAMES:", total_frames, flush=True)

FRAMES_DIR = os.path.join(TMP, "frames")
os.makedirs(FRAMES_DIR, exist_ok=True)

env = os.environ.copy()
env["CUDA_VISIBLE_DEVICES"] = "0"   # single Tesla T4
env["PYTHONUNBUFFERED"] = "1"

# --- blackhole-3d: procedural Blender 5.3.1 scene (same as GitHub sharded path) ---
if template == "blackhole-3d":
    import urllib.request
    BH_SCRIPT = find_one("/kaggle/input/**/blackhole_3d.py", must=False) or find_one("/kaggle/input/**/scenes/blackhole_3d.py", must=False)
    if not BH_SCRIPT:
        raise RuntimeError("blackhole_3d.py missing in Kaggle dataset")
    BH_ASSETS = os.path.join(WORK, "assets")
    os.makedirs(BH_ASSETS, exist_ok=True)
    asset_urls = {
        "xbot.glb": "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/gltf/Xbot.glb",
        "soldier.glb": "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/gltf/Soldier.glb",
        "robot.glb": "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/gltf/RobotExpressive/RobotExpressive.glb",
        "helmet.glb": "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Models/master/2.0/DamagedHelmet/glTF-Binary/DamagedHelmet.glb",
        "space_night_1k.hdr": "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/satara_night_1k.hdr",
        "blackhole.glb": "https://huggingface.co/datasets/hxrrrrri/3d-interactive-assests/resolve/main/blackhole_blue.glb",
    }
    for name, url in asset_urls.items():
        dest = os.path.join(BH_ASSETS, name)
        if not os.path.exists(dest) or os.path.getsize(dest) < 10000:
            print("Downloading asset:", name, flush=True)
            try:
                urllib.request.urlretrieve(url, dest)
            except Exception as e:
                print("Asset download failed:", name, e, flush=True)
    # run Blender from repo root so scenes/blackhole_3d.py finds assets/
    cmd = [
        BLENDER_BIN, "--factory-startup", "-b", "--python-exit-code", "1",
        "-P", BH_SCRIPT, "--",
        "--start", "1", "--end", str(total_frames),
        "--out", FRAMES_DIR,
        "--samples", "4", "--w", "1080", "--h", "1920",
    ]
    print("Running Kaggle Blender blackhole-3d render...", flush=True)
    subprocess.run(cmd, check=True, env=env)
    pngs = sorted(glob.glob(os.path.join(FRAMES_DIR, "f_*.png")))
    print("Rendered frames:", len(pngs), "/", total_frames, flush=True)
    if len(pngs) < total_frames:
        raise RuntimeError("Incomplete blackhole render")
    audio_copy = os.path.join(TMP, "mix_final.wav")
    captions_copy = os.path.join(TMP, "captions.srt")
    shutil.copy(AUDIO, audio_copy)
    shutil.copy(CAPTIONS, captions_copy)
    final_mp4 = os.path.join(WORK, "final.mp4")
    ff = [
        "ffmpeg", "-y", "-framerate", str(fps),
        "-i", os.path.join(FRAMES_DIR, "f_%04d.png"),
        "-i", audio_copy,
        "-vf", "scale=1080:1920:flags=lanczos,subtitles=" + captions_copy + ":force_style='FontName=Arial,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=160'",
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-t", str(duration),
        "-movflags", "+faststart", final_mp4,
    ]
    print("Encoding final MP4...", flush=True)
    subprocess.run(ff, check=True, cwd=TMP)
    manifest = {"template_id": template, "duration": duration, "fps": fps, "frames": total_frames, "final_mp4": "final.mp4"}
    open(os.path.join(WORK, "manifest.json"), "w", encoding="utf-8").write(json.dumps(manifest, indent=2))
    print("FINAL_READY:", final_mp4, flush=True)
    sys.exit(0)

if template == "engine-four-stroke":
    if not ENGINE_BLEND:
        raise RuntimeError("engine.blend missing ? attach engine-blend dataset")
    cmd = [
        BLENDER_BIN, "--factory-startup", "-b", ENGINE_BLEND,
        "-P", RENDER_SCRIPT, "--",
        "--template", "engine-four-stroke",
        "--spec", SPEC,
        "--w", "720", "--h", "1280",
        "--frames", str(total_frames), "--total", str(total_frames),
        "--samples", "4", "--out", FRAMES_DIR
    ]
else:
    cmd = [
        BLENDER_BIN, "--factory-startup", "-b",
        "-P", RENDER_SCRIPT, "--",
        "--template", "generic-3d",
        "--spec", SPEC,
        "--w", "720", "--h", "1280",
        "--frames", str(total_frames), "--total", str(total_frames),
        "--samples", "4", "--out", FRAMES_DIR
    ]

print("Running cloud Blender render...", flush=True)
subprocess.run(cmd, env=env, check=True)

pngs = sorted(glob.glob(os.path.join(FRAMES_DIR, "f_*.png")))
print("Rendered frames:", len(pngs), "/", total_frames, flush=True)
if len(pngs) < total_frames:
    raise RuntimeError("Incomplete render")

# Encode final MP4 in /kaggle/working only
audio_copy = os.path.join(TMP, "mix_final.wav")
captions_copy = os.path.join(TMP, "captions.srt")
shutil.copy(AUDIO, audio_copy)
shutil.copy(CAPTIONS, captions_copy)

final_mp4 = os.path.join(WORK, "final.mp4")
cmd = [
    "ffmpeg", "-y", "-framerate", str(fps),
    "-i", os.path.join(FRAMES_DIR, "f_%04d.png"),
    "-i", audio_copy,
    "-vf", f"scale=1080:1920:flags=lanczos,subtitles={captions_copy}:force_style='FontName=Arial,FontSize=17,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=120'",
    "-map", "0:v:0", "-map", "1:a:0",
    "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "192k",
    "-t", str(duration),
    "-movflags", "+faststart", final_mp4
]
print("Encoding final MP4...", flush=True)
subprocess.run(cmd, check=True, cwd=TMP)

# Small manifest for debugging
manifest = {
    "template_id": template,
    "duration": duration,
    "fps": fps,
    "frames": total_frames,
    "final_mp4": "final.mp4"
}
open(os.path.join(WORK, "manifest.json"), "w", encoding="utf-8").write(json.dumps(manifest, indent=2))

print("FINAL_READY:", final_mp4, flush=True)
