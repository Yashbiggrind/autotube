import argparse, glob, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAILY = os.path.join(ROOT, "daily")
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
if not os.path.exists(PY):
    PY = sys.executable
STOP_FLAG = os.path.join(DAILY, "STOP")

def log(msg):
    print(time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg, flush=True)

def run(cmd, cwd=ROOT):
    log("RUN: " + " ".join(str(c) for c in cmd))
    rc = subprocess.Popen(cmd, cwd=cwd).wait()
    if rc != 0:
        raise RuntimeError(f"Command failed ({rc}): {cmd}")

def find_blender():
    for cand in [
        r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
    ]:
        if os.path.exists(cand):
            return cand
    m = glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe")
    return sorted(m)[-1] if m else None

def one_cycle(no_upload=False):
    if os.path.exists(STOP_FLAG):
        log("STOP flag found ? exiting.")
        return False
    log("1) Finding hookable topic + generating 30s script...")
    run([PY, os.path.join(DAILY, "find_topic.py")])

    spec = json.load(open(os.path.join(DAILY, "job_spec.json"), encoding="utf-8-sig"))
    vid = spec.get("id", "daily")
    tpl = spec.get("template_id", "generic-3d")
    duration = float(spec.get("duration", 30))
    fps = int(spec.get("fps", 30))
    total_frames = int(duration * fps)
    log(f"VIDEO: {vid} | template={tpl} | {duration}s @ {fps}fps = {total_frames} frames")

    log("2) Generating continuous human-like voice + SFX + BGM + word captions...")
    run([PY, os.path.join(DAILY, "make_audio.py")])

    frames_dir = os.path.join(DAILY, f"frames_{vid}")
    os.makedirs(frames_dir, exist_ok=True)
    blender = find_blender()
    if not blender:
        raise RuntimeError("Blender not found on this machine")

    if tpl == "engine-four-stroke":
        blend = os.path.join(ROOT, "tools", "blender-skills", "engine-model", "blender", "engine.blend")
        if not os.path.exists(blend):
            raise RuntimeError(f"Missing engine blend: {blend}")
        log("3) Rendering 900 frames offline with Blender EEVEE (engine template)...")
        run([
            blender, "--factory-startup", "-b", blend,
            "-P", os.path.join(DAILY, "render_local_eevee.py"), "--",
            "--w", "720", "--h", "1280", "--frames", str(total_frames),
            "--start", "0", "--total", str(total_frames), "--cycles", "2.0",
            "--out", frames_dir
        ])
    else:
        log("3) Rendering 900 frames offline with Blender EEVEE (generic 3D template)...")
        run([
            blender, "--factory-startup", "-b",
            "-P", os.path.join(DAILY, "generic_3d_scene.py"), "--",
            "--w", "720", "--h", "1280", "--frames", str(total_frames),
            "--start", "0", "--total", str(total_frames),
            "--spec", os.path.join(DAILY, "job_spec.json"),
            "--out", frames_dir
        ])

    pngs = sorted(glob.glob(os.path.join(frames_dir, "f_*.png")))
    if len(pngs) < total_frames:
        raise RuntimeError(f"Incomplete frames: {len(pngs)}/{total_frames}")
    log(f"Frames complete: {len(pngs)}/{total_frames}")

    final_out = os.path.join(ROOT, "output", f"{vid}_1080x1920.mp4")
    log("4) Burning captions + muxing audio + upscaling 1080x1920...")
    run([
        PY, os.path.join(DAILY, "assemble_video.py"),
        "--frames", frames_dir,
        "--spec", os.path.join(DAILY, "job_spec.json"),
        "--out", final_out
    ])

    if not no_upload:
        log("5) Uploading to YouTube...")
        run([
            PY, os.path.join(DAILY, "upload_daily.py"),
            "--video", final_out,
            "--spec", os.path.join(DAILY, "job_spec.json")
        ])
    else:
        log("Skipped upload (--no-upload).")
    return True

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--interval", type=int, default=3600)
    args = ap.parse_args()

    log("AutoTube autonomous cycle daemon started.")
    log(f"Interval after each video: {args.interval} seconds (1 hour default).")
    log("Create daily\\STOP file to stop gracefully.")

    while True:
        try:
            ok = one_cycle(no_upload=args.no_upload)
            if not ok or args.once:
                break
            log(f"Video cycle complete. Sleeping {args.interval}s (checking STOP every 30s)...")
            waited = 0
            while waited < args.interval:
                if os.path.exists(STOP_FLAG):
                    log("STOP flag detected during sleep ? exiting.")
                    return
                time.sleep(30)
                waited += 30
        except Exception as e:
            log(f"CYCLE ERROR: {e}")
            if args.once:
                raise
            log("Retrying after 60s...")
            time.sleep(60)

if __name__ == "__main__":
    main()
