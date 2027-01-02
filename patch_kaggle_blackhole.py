import pathlib
p = pathlib.Path("kaggle_kernel/run_cloud.py")
s = p.read_text(encoding="utf-8")

marker = 'if template == "engine-four-stroke":'
if 'blackhole-3d' not in s:
    block = '''# --- blackhole-3d: procedural Blender 5.3.1 scene (same as GitHub sharded path) ---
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

'''
    if marker in s:
        s = s.replace(marker, block + marker, 1)
        p.write_text(s, encoding="utf-8")
        print("PATCHED: blackhole-3d branch added to run_cloud.py")
    else:
        print("WARN: engine-four-stroke marker not found; inspect run_cloud.py")
else:
    print("Already patched with blackhole-3d")