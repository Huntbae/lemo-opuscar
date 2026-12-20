#!/bin/bash
# render.cjs 가 찍은 프레임을 MP4 로 묶는다. 부분 프레임이 있으면 평균해 모션블러를 만든다.
#
#   bash encode.sh <frames 폴더> <out.mp4> [--audio score.wav] [--lufs -14] [--crf 16]
#
# fps·sub 는 frames/render.json 에서 읽는다(없으면 --fps 60 --sub 1 로 지정).
# --audio 를 주면 소리를 붙이고, --lufs 를 주면 그 음량을 목표로 맞춘다(먼저 재고, 잰 값으로 맞춘다).
# 인코딩이 끝나면 완성 파일의 음량과 피크를 다시 재서 알려 준다. 피크가 뾰족한 음원은 목표에 못 미칠 수 있다.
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
loud_json() {   # $1=파일 → loudnorm 측정값(JSON 한 줄)
  ffmpeg -hide_banner -nostats -i "$1" -vn -af "loudnorm=I=${LUFS:--14}:TP=-3:LRA=11:print_format=json" -f null - 2>&1 \
    | python3 -c "import sys,json; t=sys.stdin.read(); print(json.dumps(json.loads(t[t.rindex('{'):t.rindex('}')+1])))"
}
if [ -n "$AUDIO" ]; then
  A_IN=(-i "$AUDIO")
  AF="anull"
  if [ -n "$LUFS" ]; then
    # 두 번에 나눠 맞춘다: 먼저 재고, 잰 값을 넣어 맞춘다. 피크 목표를 -3 으로 잡아 AAC 인코딩 뒤에도 -2 dBTP 근처에 머물게 한다.
    M=$(loud_json "$AUDIO")
    AF=$(python3 -c "import sys,json; d=json.loads(sys.argv[1]); print('loudnorm=I=%s:TP=-3:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=false' % (sys.argv[2], d['input_i'], d['input_tp'], d['input_lra'], d['input_thresh'], d['target_offset']))" "$M" "$LUFS")
  fi
  A_OUT=(-map 0:v -map 1:a -af "$AF" -c:a aac -b:a 192k -ar 48000 -shortest)
fi
ffmpeg -hide_banner -loglevel error -y -framerate "$IN_RATE" -i "$FR/f_%06d.jpg" "${A_IN[@]}" \
  -vf "$VF" -r "$FPS" -c:v libx264 -preset medium -crf "$CRF" -movflags +faststart "${A_OUT[@]}" "$OUT"
ffprobe -v error -select_streams v:0 -count_frames -show_entries stream=nb_read_frames,r_frame_rate,width,height:format=duration \
  -of default=nw=1 "$OUT"
if [ -n "$AUDIO" ] && [ -n "$LUFS" ]; then
  python3 -c "
import sys,json
d=json.loads(sys.argv[1]); t=float(sys.argv[2]); i=float(d['input_i']); tp=float(d['input_tp'])
print(f'인코딩 후 음량: {i:.1f} LUFS, 피크 {tp:.1f} dBTP (목표 {t:g} LUFS)')
if i < t - 1: print('  목표보다 작습니다. 음원의 피크가 뾰족해 피크 한도 안에서는 더 올릴 수 없습니다. 음원을 더 고르게 만들거나 이 값으로 납품합니다.')
if tp > -1: print('  피크가 -1 dBTP 를 넘습니다. 재생 기기에서 찌그러질 수 있으니 음원을 낮춰 다시 인코딩하세요.')
" "$(loud_json "$OUT")" "$LUFS"
fi
echo "완료: $OUT"
