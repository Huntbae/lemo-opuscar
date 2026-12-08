"""홍보영상 낭독 음성을 문장별 파일로 만든다. 설계도(spec)의 narration 목록을 읽어 001.wav, 002.wav … 로 저장한다.

    python promo_voice.py 설계도.spec.json --engine supertonic --voice F1 --out 음성폴더
    python promo_voice.py 설계도.spec.json --engine edge --voice ko-KR-SunHiNeural --out 음성폴더

엔진
  supertonic  기기 안에서 도는 공개 모델(Supertone Supertonic 3). 글이 밖으로 나가지 않는다.  pip install supertonic
  edge        Microsoft Edge의 '소리 내어 읽기' 음성. 글을 Microsoft 서버로 보낸다.        pip install edge-tts
문장 단위로 따로 만들기 때문에 문장 사이 쉼은 음성 배치(promo_audio.py)가 자막 시각에 맞춰 넣는다.
"""
import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("spec")
ap.add_argument("--engine", choices=["supertonic", "edge"], required=True)
ap.add_argument("--voice", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--speed", type=float, default=1.0)
ap.add_argument("--lang", default="ko")
ap.add_argument("--ffmpeg", default="ffmpeg")
ap.add_argument("--only", default="", help="다시 만들 문장 번호(쉼표로 구분). 비우면 전부")
a = ap.parse_args()

lines = json.loads(Path(a.spec).read_text(encoding="utf8"))["narration"]
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
only = {int(x) for x in a.only.split(",") if x.strip()}
todo = [(i + 1, n["say"]) for i, n in enumerate(lines) if not only or (i + 1) in only]


def to_wav(src, dst):
    """48kHz 모노 wav로 맞춘다."""
    subprocess.run([a.ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(dst)], check=True)


if a.engine == "supertonic":
    from supertonic import TTS

    tts = TTS(auto_download=True)
    style = tts.get_voice_style(voice_name=a.voice)
    for i, text in todo:
        wav, dur = tts.synthesize(text, voice_style=style, lang=a.lang, speed=1.05 * a.speed)
        tmp = out / f"{i:03d}.raw.wav"
        tts.save_audio(wav, str(tmp))
        to_wav(tmp, out / f"{i:03d}.wav")
        tmp.unlink()
        print(f"{i:03d} {float(dur.sum() if hasattr(dur, 'sum') else dur):5.2f}s  {text}", flush=True)
else:
    import edge_tts

    rate = f"{round((a.speed - 1) * 100):+d}%"

    async def run():
        for i, text in todo:
            tmp = out / f"{i:03d}.mp3"
            await edge_tts.Communicate(text, a.voice, rate=rate).save(str(tmp))
            to_wav(tmp, out / f"{i:03d}.wav")
            tmp.unlink()
            print(f"{i:03d}  {text}", flush=True)

    asyncio.run(run())
print(f"문장 {len(todo)}개 → {out}")
