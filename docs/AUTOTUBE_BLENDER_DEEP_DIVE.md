# AutoTube + Blender Deep Dive

## Architecture
- Trigger: GitHub Actions workflow_dispatch
- Orchestrator: blackhole-render.yml splits 900 frames into 15 shards x 60 frames
- Render: ubuntu-latest -> Blender 5.3.1 -> download free GLB/HDR assets -> restore checkpoints -> render sub-batches 15 frames -> upload PNG artifacts
- Recovery: missing-frames.yml renders exact ranges; final-assemble.yml merges all artifacts, verifies 900 frames, audio/captions, encodes final MP4; blackhole-heal.yml cron retries failed jobs up to 5 attempts
- Audio: edge-tts/gTTS/espeak + numpy SFX + ffmpeg loudnorm -14 LUFS + captions.srt
- Final encode: ffmpeg 1080x1920 30fps H.264 CRF16 + AAC 192k + burned captions

## Blender
Command:
/opt/blender/blender --factory-startup -b --python-exit-code 1 -P scenes/blackhole_3d.py -- --start S --end E --out frames --samples 16 --w 1080 --h 1920

Script builds procedural world, black hole, accretion disk, particles, 6 camera acts, imports xbot.glb/blackhole.glb/space_night_1k.hdr, Blender 5.3-safe compositor Glare, skips existing frames, verifies frame count.

Known visual limit: xbot test robot character, torus black hole, no volumetrics/real lensing, CPU 16 samples. Upgrade path: high-poly spacesuit astronaut, volumetric plasma, GPU rendering.