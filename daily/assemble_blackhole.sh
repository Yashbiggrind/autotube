#!/usr/bin/env bash
set -euo pipefail
sed -i 's/\r$//' daily/assemble_blackhole.sh || true
ffmpeg -y -framerate 30 -start_number 1 -i frames/f_%04d.png -i daily/audio/mix_final.wav \
  -vf "scale=1080:1920:flags=lanczos,subtitles=daily/audio/captions.srt:force_style='FontName=Arial,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=160'" \
  -map 0:v:0 -map 1:a:0 -c:v libx264 -crf 16 -pix_fmt yuv420p \
  -c:a aac -b:a 192k -t 30 -movflags +faststart final_blackhole.mp4
ffprobe -v error -show_entries format=duration:stream=width,height,r_frame_rate,codec_name -of default=noprint_wrappers=1 final_blackhole.mp4