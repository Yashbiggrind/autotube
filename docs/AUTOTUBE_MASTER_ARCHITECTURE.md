# AUTOTUBE + VIDSTUBE MASTER ARCHITECTURE & OPERATIONS MANUAL

## 1. SYSTEM OVERVIEW
AutoTube is a fully automated cloud video production factory that:
- Takes a topic/script or deterministic spec
- Splits/plans scenes and shots
- Generates voiceover, SFX, and captions
- Auto-downloads free 3D assets (GLB/HDR)
- Renders 1080x1920 vertical 3D videos in parallel on GitHub Actions using headless Blender 5.3.1
- Merges frames with checkpoint/resume and auto-healing
- Encodes H.264/AAC MP4 via FFmpeg
- Uploads privately to YouTube via YouTube Data API v3 (or outputs artifact for review)
- Also includes a planned VidsTube module: 10 Google Vids browser profiles generating 15s clips stitched into multi-scene videos.

## 2. LOCAL & CLOUD ENVIRONMENT
- Workspace: C:\Users\Vansh\AutoTube
- Repo: https://github.com/Yashbiggrind/autotube (branch main, public for free GitHub Actions minutes)
- Local runtime: Windows PowerShell 5.1, Python 3.11/3.12/3.14, .venv, ffmpeg, node, git, gh CLI 2.108.0, Blender 5.3 local, kaggle CLI
- GitHub Secrets: GROQ_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY, YT_TOKEN_JSON, CLIENT_SECRET_JSON, KAGGLE_USERNAME (yashbassta), KAGGLE_KEY
- GitHub Variables: AUTOTUBE_STOP=0, PRIVACY_STATUS=private, optional NICHE, SEARCH_QUERIES, REDDIT_SUBS, USE_HACKERNEWS
- Gitignore: .env, .env.bak, token.json, client_secret.json ignored. Fix applied: work*/ anchored to /work*/ so .github/workflows is tracked.

## 3. GITHUB ACTIONS WORKFLOWS
1. blackhole-render.yml:
   - workflow_dispatch inputs total_frames(900), workers(15), samples(16)
   - plan job splits 1..900 into 15 chunks x 60 frames
   - render matrix: ubuntu-latest, free disk (swap-storage: false), Blender 5.3.1 install, downloads xbot/soldier/robot/helmet/HDRI/blackhole assets, restore checkpoint artifact with merge-multiple+run-id+github-token, renders sub-batches of 15 frames via Blender, uploads frames artifact always(), fails shard if incomplete
   - assemble job: downloads frames-* merge, verifies 900, generates audio/captions, ffmpeg encodes final_blackhole.mp4, uploads final-blackhole-video artifact
2. missing-frames.yml:
   - Takes ranges input (e.g. 344-352,353-360,838-840), plans matrix of ranges, installs Blender/assets, renders only those frames, uploads missing-<start>-<end> artifacts
3. final-assemble.yml:
   - Waits/merges artifacts from run IDs 53185462811, 53266646364, 53266971559 via gh api + curl + unzip into frames/, verifies 900, generates audio/captions, encodes final MP4, uploads final-blackhole-video
4. blackhole-heal.yml:
   - Cron every 30m; checks last blackhole-render run; if completed failure and attempt < 5, runs gh run rerun --failed
5. daily.yml (legacy):
   - Disabled. Ran 2D pipeline.py with cron 30 13 * * *. Produced low-quality 2D slideshow; replaced by 3D path.
6. autotube-cloud.yml (legacy):
   - Kaggle-based 3D path: GitHub Actions writes dataset/audio, pushes Kaggle kernel yashbassta/autotube-cloud, watchdog polls status (GPU queue issue fixed by enable_gpu false + QUEUED_RESTART_MIN=240), downloads final.mp4, uploads YouTube.

## 4. BLENDER 5.3 HEADLESS ENGINE
Invocation:
/opt/blender/blender --factory-startup -b --python-exit-code 1 -P scenes/blackhole_3d.py -- --start S --end E --out frames --samples 16 --w 1080 --h 1920
Scene script internals:
- resets factory empty, sets Cycles CPU, samples, OIDN denoise, adaptive sampling, bounces, 1080x1920, PNG RGB, 30fps, 1..900, motion blur 0.35, AgX Medium High Contrast, exposure 0.15
- materials: Principled with fallback socket names (Base Color, Metallic, Roughness, Transmission Weight/Transmission, Emission Color/Emission), Emission, glass transmission, rim via LayerWeight+ColorRamp+MixShader, accretion plasma via TexCoord->Mapping->Noise->ColorRamp->Emission
- world: HDRI environment (space_night_1k.hdr) + procedural stars noise + nebula noise + Add Shader
- black hole: BH_Root empty, black sphere r2.2, photon rim shell r2.38, accretion torus major4.5 minor0.35 z-scale0.18, outer blue disk torus 7.5/0.5 z0.10, Einstein rings, 18 random lens arcs, 260 icosphere plasma particles in DiskSpin
- character: tries xbot.glb, soldier.glb, robot.glb, astronaut.glb, helmet.glb; validates file size >10KB and magic glTF; normalizes bounding box to 1.85m height; parents to Astronaut empty; tries assign action (Blender 5.3 action.fcurves missing -> ACTION_ASSIGN_WARN; layered/slotted actions need newer API)
- lights: SunKey energy 2.5 cool white; area DiskGlow warm 2600, RimBlue 950, FillSoft 650
- camera: 35mm MainCamera with TRACK_TO target empty; key_cam/key_obj helpers with BEZIER/CONSTANT interpolation
- 6 acts across 1-900 frames: hook push-in, orbit, horizon approach/disappear, spaghettification stretch + force lines, supermassive scale, pullback disappearance; disk/particles rotate linearly
- compositor: Blender 5.3 compositing_node_group with RLayers->Glare FOG_GLOW->NodeGroupOutput/Composite, fallback to old use_nodes; logs COMPOSITOR_READY; Lensdist removed due to API crash
- render loop: skips existing frames >1000 bytes (SKIP_EXISTING), logs RENDERED, counts range, raises if incomplete so exit code 1 triggers retry.

## 5. AUDIO, TTS, SFX & CAPTIONS PIPELINE
daily/make_audio_blackhole.py:
- 6 timed narration lines; TTS primary edge-tts voice en-US-AndrewMultilingualNeural rate +4% pitch -2Hz; fallbacks gTTS then espeak-ng
- audio fitting with ffmpeg atempo if over slot
- synthesized SFX with numpy: impact (low sine+noise decay), whoosh (filtered noise envelope), riser (sine sweep), drone (40/80/120Hz with LFO)
- mixes narration+SFX in 30s 48kHz stereo buffer, fade in/out, loudnorm -14 LUFS TP -1.5 LRA 11 -> daily/audio/mix_final.wav
- writes 6 captions to daily/audio/captions.srt
Final encode: ffmpeg -framerate 30 -start_number 1 -i frames/f_%04d.png -i mix_final.wav -vf scale=1080:1920:flags=lanczos,subtitles=captions.srt:force_style='FontName=Arial,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=160' -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a aac -b:a 192k -t 30 -movflags +faststart final_blackhole.mp4

## 6. ASSETS & AUTO-DOWNLOAD SYSTEM
Assets folder contains: xbot.glb, soldier.glb, robot.glb, helmet.glb, astronaut.glb, blackhole.glb, space_night_1k.hdr.
Sources:
- Three.js GLTF samples (Xbot, Soldier, RobotExpressive)
- Khronos glTF-Sample-Models (DamagedHelmet)
- Poly Haven HDRI (satara_night_1k.hdr)
- Hugging Face dataset blackhole_blue.glb
- NASA-3D-Resources Astronaut.glb (local copy present ~745KB)
Validation: size > 10KB and magic bytes glTF before import. Logs GLB_IMPORTED / ASSET_SKIP / ASSET_NOT_GLB.
Workflows re-download assets inside each runner with curl -L --fail --retry.

## 7. SHARDING, CHECKPOINT, HEAL & RECOVERY MATH
- 900 frames = 15 shards x 60 frames; each shard renders 4 sub-batches x 15 frames (limits memory/time)
- Checkpoint: download prior artifact frames-<start>-<end> with merge-multiple: true, run-id, github-token so nested folders flatten into frames/
- Without merge-multiple, SKIP_EXISTING fails and re-renders all 60 -> 100-min timeout (observed 43-57/60 incomplete)
- Upload always(), fail shard if count < expected
- missing-frames.yml renders exact missing ranges in parallel
- final-assemble.yml merges multiple runs artifacts by filename, verifies 900, renders any last missing inline
- blackhole-heal.yml cron 30m reruns failed jobs up to attempt 5
- Measured CPU speed: ~66 sec/frame at 16 samples 1080x1920; 60 frames ~66-70 min; step timeout 100m, job 120m

## 8. YOUTUBE UPLOAD & OAUTH
daily/upload_daily.py uses google-api-python-client + google-auth-oauthlib with token.json (secret YT_TOKEN_JSON) and client_secret.json (secret CLIENT_SECRET_JSON). Uploads final mp4 with title/description/tags from spec and PRIVACY_STATUS (private default). For new channel: create OAuth client, run youtube_auth.py, store token in repo/secret. No auto-upload happens in blackhole-render/final-assemble workflows—artifacts only, manual review required.

## 9. LLM ROUTING & SPEC GENERATION
daily/find_topic.py pulls Google News RSS, Reddit (todayilearned, interestingasfuck, space, science), optional Hacker News. Calls LLM chain: Groq (openai/gpt-oss-120b), Gemini (gemini-3.8-flash / gemini-flash-latest), OpenRouter (google/gemma-4-31b-it:free). Validates narration 55-95 words, choose_template(topic), build_spec -> daily/job_spec.json.
Important: find_topic.py overwrites job_spec.json; deterministic runs bypass it via cp daily/engine_spec.json daily/job_spec.json or cp daily/blackhole_spec.json.
Quotas: Groq free ~100-1000 req/day; Gemini flash free limits; OpenRouter free models rotate.

## 10. LEGACY / SECONDARY PIPELINES
- 2D pipeline.py + engine/ (core, scenes talk/xray/blood/stat/graph/timer/icon, character, sfx) using edge-tts, Pexels/Pollinations/HF/Gemini images, ffmpeg slideshow -> YouTube
- story_engine.py, story_imgs.py, story_motion.py, story_finish.py: image-motion short story path
- make_video.py, make_video2.py, make_viral.py, make_anim.py, autotube_all_in_one.py
- Kaggle kernel path: kaggle_kernel/kernel-metadata.json, run_cloud.py, daily/render_cloud.py for engine-four-stroke blend (engine.blend from yashbassta/engine-blend dataset)
- local run_autotube.ps1: DNS check, skip if uploaded today, fallback stored storyboards
- Windows Task Scheduler AutoTube-Morning/Afternoon/Evening (disable while cloud runs)
- fix scripts: fix_autotube.ps1, fix_blackhole_v2/v3/v4.ps1, setup_blackhole.ps1

## 11. VIDSTUBE PIVOT (10 GOOGLE VIDS IDS)
Plan:
- Create 10 isolated Chrome profiles (profiles\id1..id10) with remote debugging ports 9222-9231, each logged into separate Google account
- LLM splitter creates 15s clip prompts with continuous character/style
- Each profile generates one 15s clip via vids.new; export to inbox\clip_XX.mp4 (manual or Playwright CDP automation)
- PowerShell watcher concatenates clips (ffmpeg concat, scale 1080x1920, fps 30), adds TTS voiceover/captions/SFX, uploads to new channel
- Important: Google Vids has no public free API; multi-account automated signup risks suspension; keep manual verification/login per profile; daily limits apply.

## 12. QUOTAS & FREE INFRASTRUCTURE OPTIONS
- GitHub Actions: unlimited free minutes for public repos; 2000 min/mo private; ubuntu-latest 4vCPU/16GB
- Modal: $30/mo free credit but requires payment method to unlock; T4 ~50h; L40S parallel
- JANCTION Render: 0.1 JPY/GPU-sec; free welcome credit; HTTP API; 1080p ~11.8 GPU-sec/frame
- Google Colab free T4: ~12h session limits, resumable; good for final high-sample passes
- Groq free tier; edge-tts free unofficial; Kokoro local TTS Apache2; YouTube API daily upload quota (~6/day default)
- Kaggle free GPU queue unreliable (12h+ QUEUED); CPU batch starts fast but slow render

## 13. POWERSHELL 5.1 QUIRKS & GOTCHAS
- Interactive console: elseif/else after closed if block fails; wrap in & { ... } scriptblock or save .ps1 and run with -File
- Do not paste huge here-strings directly into console; use notepad to save script file
- `>` redirection corrupts binary zip; use curl -o or gh api with byte stream
- curl on Windows: use curl.exe -4 --http1.1 -L --fail --retry ... to avoid IPv6/Azure stalls; show progress with -#
- gh api --jq can be stripped of quotes in PS; prefer ConvertFrom-Json in PowerShell
- Timezone: [datetime] with Z in PS5.1 may parse local; use [datetimeoffset]::Parse(...).UtcDateTime
- `||` unsupported in PS5.1; use `; if ($LASTEXITCODE -ne 0) { ... }`
- UTF-8 BOM vs no BOM: use New-Object System.Text.UTF8Encoding($false) for LF scripts; strip non-ASCII if PS errors on smart quotes

## 14. COMPLETE COMMAND PLAYBOOK
Auth/CLI:
gh auth status; gh secret list -R Yashbiggrind/autotube; gh variable list -R Yashbiggrind/autotube
Workflows:
gh workflow list -R Yashbiggrind/autotube
gh workflow run blackhole-render.yml -R Yashbiggrind/autotube --ref main -f total_frames=900 -f workers=15 -f samples=16
gh workflow run missing-frames.yml -R Yashbiggrind/autotube --ref main -f ranges="344-352,353-360,838-840"
gh workflow run final-assemble.yml -R Yashbiggrind/autotube --ref main
gh run list -R Yashbiggrind/autotube --workflow blackhole-render.yml --limit 3
gh run view <ID> -R Yashbiggrind/autotube --verbose
gh run watch <ID> -R Yashbiggrind/autotube --exit-status
gh run cancel <ID> -R Yashbiggrind/autotube
gh run rerun <ID> --failed -R Yashbiggrind/autotube
gh run download <ID> -R Yashbiggrind/autotube -n final-blackhole-video -D .\out_blackhole
Job logs via API when run active:
gh api repos/Yashbiggrind/autotube/actions/jobs/<JOB_ID>/logs > job.log
Artifacts list:
gh api repos/Yashbiggrind/autotube/actions/runs/<RUN_ID>/artifacts
Git sync:
git pull --rebase --autostash origin main; git add ...; git commit -m ...; git push
Blender local preview:
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --factory-startup -b --python-exit-code 1 -P scenes\blackhole_3d.py -- --start 1 --end 5 --out preview_frames --samples 4 --w 540 --h 960
FFmpeg final encode command as above.

## 15. KNOWN ISSUES & S-TIER UPGRADE ROADMAP
Current limits:
- Character is xbot.glb robot; Blender 5.3 action.fcurves missing -> animation loop not applied -> static/awkward motion
- Black hole is emissive tori + particles, not volumetric plasma or real lensing
- HDRI is terrestrial night sky; no deep-space nebula volumetrics
- No DOF/lens distortion; only Glare bloom
- CPU 16 samples soft; hard CONSTANT camera cuts
Upgrades:
- Replace character with high-poly rigged spacesuit astronaut + PBR textures; fix layered/slotted action API
- Add volumetric accretion disk (Mantaflow/OpenVDB) + OSL/screen-space gravitational lensing
- Deep-space HDRI + volumetric nebula
- GPU render (Modal/JANCTION/Vast/Colab T4) at 32-64+ samples, DOF, compositor grade
- Smooth Bezier cinematic camera paths/transitions
- Parallel chunk strategy (4-5 Kaggle CPU sessions or GPU) for fast 30s+ renders
- VidsTube multi-profile Google Vids stitching for rapid 15s clip assembly as alternative fast path