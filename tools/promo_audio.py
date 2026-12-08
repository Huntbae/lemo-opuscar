"""홍보영상에 낭독 음성과 배경음악을 입힌다.

    python promo_audio.py 설계도.spec.json --video 영상.mp4 --voices 음성폴더 [--bgm 배경음악.wav] --out 결과.mp4

  - 문장별 음성(001.wav …)을 자막이 뜨는 시각에 맞춰 놓는다. 문장 사이에는 쉼(기본 0.35초)을 둔다.
  - 한 문장이 제 자리보다 길면 조금 빠르게(최대 1.15배) 읽히고, 그래도 넘치면 다음 문장을 뒤로 민다.
  - 배경음악은 영상 길이에 맞춰 반복·자르고, 음성이 나올 때 저절로 작아지게 한다.
  - 영상은 다시 인코딩하지 않는다(소리만 새로 만든다).
"""
import argparse
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("spec")
ap.add_argument("--video", required=True)
ap.add_argument("--voices", default="")
ap.add_argument("--bgm", default="")
ap.add_argument("--out", required=True)
ap.add_argument("--lead", type=float, default=0.3, help="자막이 뜬 뒤 음성이 시작되기까지(초)")
ap.add_argument("--gap", type=float, default=0.35, help="문장 사이 최소 쉼(초)")
ap.add_argument("--max-tempo", type=float, default=1.15)
ap.add_argument("--voice-db", type=float, default=-17.0, help="음성 크기(RMS, dBFS)")
ap.add_argument("--bgm-db", type=float, default=-18.0, help="배경음악 크기(음성 없을 때, 원본 대비 dB)")
ap.add_argument("--ffmpeg", default="ffmpeg")
ap.add_argument("--narration-out", default="", help="낭독만 담은 wav도 저장")
a = ap.parse_args()

SR = 48000
spec = json.loads(Path(a.spec).read_text(encoding="utf8"))
DUR = float(spec["duration"])
tmpdir = Path(tempfile.mkdtemp(prefix="cvaudio_"))


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        assert w.getsampwidth() == 2, f"{path}: 16비트 wav가 아닙니다"
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            x = x.reshape(-1, w.getnchannels()).mean(axis=1)
        sr = w.getframerate()
    if sr != SR:
        raise SystemExit(f"{path}: 표본화 주파수가 {sr}Hz 입니다. promo_voice.py 로 만든 48kHz 파일을 쓰십시오.")
    return x


def trim(x, thr=0.004):
    """앞뒤 무음을 잘라 낸다(앞 0.02초, 뒤 0.08초 남김)."""
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0:
        return x[:0]
    return x[max(0, idx[0] - int(0.02 * SR)): min(len(x), idx[-1] + int(0.08 * SR))]


def speech_rms(x):
    """말소리가 있는 부분만의 크기."""
    if len(x) == 0:
        return 0.0
    win = int(0.05 * SR)
    n = len(x) // win
    if n == 0:
        return float(np.sqrt(np.mean(x * x)))
    e = np.sqrt(np.mean(x[: n * win].reshape(n, win) ** 2, axis=1))
    act = e[e > max(1e-4, e.max() * 0.1)]
    return float(np.sqrt(np.mean(act * act))) if len(act) else 0.0


def tempo(path_in, factor):
    out = tmpdir / (Path(path_in).stem + f".t{factor:.3f}.wav")
    subprocess.run([a.ffmpeg, "-y", "-loglevel", "error", "-i", str(path_in), "-af", f"atempo={factor:.4f}", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(out)], check=True)
    return read_wav(out)


inputs = ["-i", a.video]
filters = []
have_voice = bool(a.voices)
report = []
if have_voice:
    lines = spec["narration"]
    track = np.zeros(int((DUR + 1.0) * SR), np.float32)
    target = 10 ** (a.voice_db / 20)
    prev_end = 0.0
    for i, n in enumerate(lines):
        f = Path(a.voices) / f"{i + 1:03d}.wav"
        if not f.exists():
            raise SystemExit(f"음성 파일이 없습니다: {f}")
        x = trim(read_wav(f))
        start = max(n["t0"] + a.lead, prev_end + a.gap)
        limit = (lines[i + 1]["t0"] + a.lead - a.gap) if i + 1 < len(lines) else DUR - 0.2
        d = len(x) / SR
        fac = 1.0
        if start + d > limit and limit - start > 0.5:
            fac = min(a.max_tempo, d / (limit - start))
            if fac > 1.005:
                wav_tmp = tmpdir / f"{i + 1:03d}.trim.wav"
                with wave.open(str(wav_tmp), "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
                    w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
                x = trim(tempo(wav_tmp, fac))
                d = len(x) / SR
            else:
                fac = 1.0
        r = speech_rms(x)
        if r > 0:
            x = x * (target / r)
        s0 = int(start * SR)
        x = x[: max(0, len(track) - s0)]
        track[s0: s0 + len(x)] += x
        over = start + d - limit
        report.append(dict(n=i + 1, start=round(start, 2), dur=round(d, 2), tempo=round(fac, 3), late=round(start - (n["t0"] + a.lead), 2), over=round(max(0.0, over), 2), text=n["text"]))
        prev_end = start + d
    track = track[: int(DUR * SR)]
    peak = float(np.abs(track).max())
    if peak > 0.97:
        track = np.tanh(track / peak * 1.2) / np.tanh(1.2) * 0.97  # 드물게 튀는 부분만 부드럽게 누른다
    nar = Path(a.narration_out) if a.narration_out else tmpdir / "narration.wav"
    with wave.open(str(nar), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(track, -1, 1) * 32767).astype(np.int16).tobytes())
    inputs += ["-i", str(nar)]

if a.bgm:
    inputs += ["-stream_loop", "-1", "-i", a.bgm]
    bi = 2 if have_voice else 1
    fade = f"afade=t=in:st=0:d=1.5,afade=t=out:st={max(0, DUR - 3.0):.2f}:d=3.0"
    filters.append(f"[{bi}:a]aresample={SR},aformat=channel_layouts=stereo,atrim=0:{DUR:.3f},volume={a.bgm_db}dB,{fade}[bg]")
if have_voice and a.bgm:
    filters.append("[1:a]aformat=channel_layouts=stereo,asplit=2[v1][v2]")
    filters.append("[bg][v1]sidechaincompress=threshold=0.02:ratio=6:attack=40:release=700:makeup=1[duck]")
    filters.append("[v2][duck]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]")
elif have_voice:
    filters.append("[1:a]aformat=channel_layouts=stereo,alimiter=limit=0.95[a]")
elif a.bgm:
    filters.append("[bg]alimiter=limit=0.95[a]")
else:
    raise SystemExit("--voices 나 --bgm 가운데 하나는 있어야 합니다.")

Path(a.out).parent.mkdir(parents=True, exist_ok=True)
cmd = [a.ffmpeg, "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filters), "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{DUR:.3f}", "-movflags", "+faststart", a.out]
subprocess.run(cmd, check=True)
if report:
    fast = [r for r in report if r["tempo"] > 1.005]
    late = [r for r in report if r["late"] > 0.05]
    over = [r for r in report if r["over"] > 0.05]
    print(json.dumps(dict(sentences=len(report), speech_seconds=round(sum(r["dur"] for r in report), 1), sped_up=[(r["n"], r["tempo"]) for r in fast],
                          pushed_late=[(r["n"], r["late"]) for r in late], overrun=[(r["n"], r["over"]) for r in over]), ensure_ascii=False))
print("완료 →", a.out)
