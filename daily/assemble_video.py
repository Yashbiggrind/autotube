import argparse, glob, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAILY = os.path.join(ROOT, "daily")
AUDIO = os.path.join(DAILY, "audio")
OUT = os.path.join(ROOT, "output")
os.makedirs(OUT, exist_ok=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mp4", default="")
    ap.add_argument("--frames", default="")
    ap.add_argument("--spec", default=os.path.join(DAILY, "job_spec.json"))
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    spec = json.load(open(args.spec, encoding="utf-8-sig")) if os.path.exists(args.spec) else {}
    vid = spec.get("id", "daily")
    out_path = args.out or os.path.join(OUT, f"{vid}_1080x1920.mp4")

    audio = os.path.join(AUDIO, "mix_final.wav")
    srt = os.path.join(AUDIO, "captions.srt")
    if not os.path.exists(audio):
        raise SystemExit("Missing audio: run make_audio.py first")
    if not os.path.exists(srt):
        raise SystemExit("Missing captions: run make_audio.py first")

    src_mp4 = args.mp4
    if not src_mp4:
        frames_dir = args.frames or ""
        pngs = sorted(glob.glob(os.path.join(frames_dir, "f_*.png"))) if frames_dir else []
        if not pngs:
            for c in [os.path.join(OUT, "engine_3d_1080x1920.mp4"), os.path.join(ROOT, "engine_3d_1080x1920.mp4")]:
                if os.path.exists(c):
                    src_mp4 = c; break
        if not src_mp4 and pngs:
            tmp_mp4 = os.path.join(DAILY, f"{vid}_raw_1080x1920.mp4")
            subprocess.run([
                "ffmpeg", "-y", "-framerate", "30",
                "-i", os.path.join(frames_dir, "f_%04d.png"),
                "-vf", "scale=1080:1920:flags=lanczos",
                "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", tmp_mp4
            ], check=True)
            src_mp4 = tmp_mp4

    if not src_mp4:
        raise SystemExit("No source MP4 or PNG frames found. Pass --mp4 or --frames")

    rel_srt = os.path.relpath(srt, DAILY).replace("\\", "/")
    cmd = [
        "ffmpeg", "-y",
        "-i", os.path.abspath(src_mp4),
        "-i", os.path.abspath(audio),
        "-vf", f"scale=1080:1920:flags=lanczos,subtitles={rel_srt}:force_style='FontName=Arial,FontSize=17,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=120'",
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-t", str(spec.get("duration", 30)),
        "-movflags", "+faststart", os.path.abspath(out_path)
    ]
    subprocess.run(cmd, check=True, cwd=DAILY)
    print("FINAL_VIDEO_READY:", out_path)

if __name__ == "__main__":
    main()
