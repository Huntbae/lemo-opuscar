#!/bin/bash
# render.cjs 가 찍은 프레임을 MP4 로 묶는다. 부분 프레임이 있으면 평균해 모션블러를 만든다.
#
#   bash encode.sh <frames 폴더> <out.mp4> [--audio score.wav] [--lufs -14] [--crf 16]
#
# fps·sub 는 frames/render.json 에서 읽는다(없으면 --fps 60 --sub 1 로 지정).
# --audio 를 주면 소리를 붙이고, --lufs 를 주면 그 음량(기본 -14 LUFS, 피크 -2 dBTP)으로 맞춘다.
set -euo pipefail
FR="${1:?frames 폴더}"; OUT="${2:?out.mp4}"; shift 2
FPS=""; SUB=""; AUDIO=""; LUFS=""; CRF=16
while [ $# -gt 0 ]; do
  case "$1" in
    --fps) FPS="$2"; shift ;; --sub) SUB="$2"; shift ;; --audio) AUDIO="$2"; shift ;;
    --lufs) LUFS="$2"; shift ;; --crf) CRF="$2"; shift ;;
    *) echo "알 수 없는 옵션: $1" >&2; exit 1 ;;
  esac; shift
done
if [ -f "$FR/render.json" ]; then
  [ -z "$FPS" ] && FPS=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['fps'])" "$FR/render.json")
  [ -z "$SUB" ] && SUB=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['sub'])" "$FR/render.json")
fi
FPS="${FPS:-60}"; SUB="${SUB:-1}"
IN_RATE=$((FPS * SUB))
if [ "$SUB" -gt 1 ]; then
  W=$(printf '1 %.0s' $(seq 1 "$SUB"))
  # tmix: 직전 SUB 장의 평균 → SUB 장마다 한 장만 골라 출력 프레임 하나로 삼는다
  VF="tmix=frames=${SUB}:weights='${W% }',select='not(mod(n-$((SUB-1))\,${SUB}))',setpts=N/(${FPS}*TB),format=yuv420p"
else
  VF="format=yuv420p"
fi
A_IN=(); A_OUT=(-an)
if [ -n "$AUDIO" ]; then
  A_IN=(-i "$AUDIO")
  AF="anull"; [ -n "$LUFS" ] && AF="loudnorm=I=${LUFS}:TP=-2:LRA=11"
  A_OUT=(-map 0:v -map 1:a -af "$AF" -c:a aac -b:a 192k -ar 48000 -shortest)
fi
ffmpeg -hide_banner -loglevel error -y -framerate "$IN_RATE" -i "$FR/f_%06d.jpg" "${A_IN[@]}" \
  -vf "$VF" -r "$FPS" -c:v libx264 -preset medium -crf "$CRF" -movflags +faststart "${A_OUT[@]}" "$OUT"
ffprobe -v error -select_streams v:0 -count_frames -show_entries stream=nb_read_frames,r_frame_rate,width,height:format=duration \
  -of default=nw=1 "$OUT"
echo "완료: $OUT"
