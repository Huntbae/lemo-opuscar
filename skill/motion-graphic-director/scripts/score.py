#!/usr/bin/env python3
"""박자 격자에 맞춘 배경음을 코드로 합성한다(표준 라이브러리만 사용, 샘플·음원 파일 없음).

  python3 score.py --bpm 120 --seconds 15 --out score.wav [--hits 0.5,2.0,7.5] [--seed 7] [--root 57]

- 킥은 매 박, 하이햇은 엇박, 베이스와 패드는 마디마다 코드 진행(i–VI–III–VII)을 따른다.
- --hits 에 장면 전환·로고 등장 시각(초)을 주면 그 자리에 짧은 강조음이 들어간다.
- 첫 마디는 패드와 하이햇만(도입), 마지막 마디는 해결음과 여운으로 끝난다.
- 같은 인자면 항상 같은 파일이 나온다. score.wav 옆에 박·마디 시각을 담은 score.beats.json 을 쓴다.
  영상 쪽 타이밍(index.html 의 BPM)과 같은 숫자를 써야 컷과 소리가 한 프레임 안에서 만난다.
"""
import argparse, json, math, random, struct, wave
from array import array

SR = 44100
TAU = 2 * math.pi


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def add(buf, start, samples, gain=1.0):
    i0 = int(start * SR)
    n = min(len(samples), len(buf) - i0)
    for i in range(max(0, -i0), n):
        buf[i0 + i] += samples[i] * gain


def kick(dur=0.28):
    out, ph = [], 0.0
    for i in range(int(dur * SR)):
        t = i / SR
        f = 48 + 110 * math.exp(-t * 38)          # 높은 음에서 낮은 음으로 빠르게 떨어지는 사인
        ph += TAU * f / SR
        out.append(math.sin(ph) * math.exp(-t * 11))
    return out


def hat(rnd, dur=0.05):
    out, prev = [], 0.0
    for i in range(int(dur * SR)):
        x = rnd.uniform(-1, 1)
        out.append((x - prev) * math.exp(-(i / SR) * 90))   # 1차 차분 = 간단한 고역 통과
        prev = x
    return out


def tone(freq, dur, attack=0.01, decay=6.0, harmonics=(1.0, 0.35, 0.12)):
    out = []
    for i in range(int(dur * SR)):
        t = i / SR
        env = min(1.0, t / attack) * math.exp(-t * decay)
        out.append(env * sum(a * math.sin(TAU * freq * (k + 1) * t) for k, a in enumerate(harmonics)))
    return out


def pad(freqs, dur):
    out = []
    for i in range(int(dur * SR)):
        t = i / SR
        env = min(1.0, t / 0.35) * min(1.0, (dur - t) / 0.45)
        out.append(env * sum(math.sin(TAU * f * t) + 0.5 * math.sin(TAU * f * 1.003 * t) for f in freqs) / len(freqs))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bpm", type=float, default=120)
    ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--out", default="score.wav")
    ap.add_argument("--hits", default="")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--root", type=int, default=57, help="으뜸음 MIDI 번호(57 = A3)")
    a = ap.parse_args()

    rnd = random.Random(a.seed)
    beat = 60.0 / a.bpm
    n_beats = int(a.seconds / beat + 1e-9)
    n_bars = max(1, math.ceil(n_beats / 4))
    buf = array("d", [0.0]) * int(a.seconds * SR)

    K, H = kick(), hat(rnd)
    prog = [0, -4, 3, -2]                                   # 단조 i–VI–III–VII (반음 간격)
    for bar in range(n_bars):
        t0 = bar * 4 * beat
        root = a.root + prog[bar % 4]
        last = bar == n_bars - 1
        add(buf, t0, pad([midi(root), midi(root + 3), midi(root + 7)], min(4 * beat, a.seconds - t0)), 0.16)
        if last:                                            # 해결: 으뜸화음 한 번, 길게
            add(buf, t0, tone(midi(a.root + 12), min(1.6, a.seconds - t0), decay=2.2), 0.30)
            add(buf, t0, K, 0.9)
            continue
        for b in range(4):
            tb = t0 + b * beat
            if tb >= a.seconds:
                break
            if bar > 0:
                add(buf, tb, K, 0.85)
            add(buf, tb + beat / 2, H, 0.22)
        if bar > 0:
            add(buf, t0, tone(midi(root - 12), beat * 0.9, decay=4.0), 0.34)
            add(buf, t0 + 1.5 * beat, tone(midi(root - 12), beat * 0.45, decay=7.0), 0.26)

    hits = [float(x) for x in a.hits.split(",") if x.strip()]
    for th in hits:                                         # 강조음: 짧고 밝은 유리 틱
        add(buf, th, tone(midi(a.root + 24), 0.22, attack=0.002, decay=16, harmonics=(1.0, 0.5, 0.3, 0.2)), 0.32)

    fade = int(0.25 * SR)                                   # 끝 0.25초 페이드
    for i in range(fade):
        buf[len(buf) - 1 - i] *= i / fade
    peak = max(1e-9, max(abs(x) for x in buf))
    g = 1.0 / peak                                          # 부드러운 포화로 피크를 눌러 소리를 고르게 한다(음량을 올릴 여유가 생긴다)
    with wave.open(a.out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(struct.pack("<%dh" % len(buf), *(int(max(-1, min(1, 0.84 * math.tanh(x * g * 2.5) / math.tanh(2.5))) * 32767) for x in buf)))
    meta = {"bpm": a.bpm, "seconds": a.seconds, "beat": [round(i * beat, 4) for i in range(n_beats)],
            "bar": [round(i * 4 * beat, 4) for i in range(n_bars)], "hits": hits}
    jpath = a.out.rsplit(".", 1)[0] + ".beats.json"
    json.dump(meta, open(jpath, "w"), indent=1)
    print(f"완료: {a.out} ({a.seconds}초, {a.bpm} BPM, 박 {n_beats}개, 마디 {n_bars}개) · {jpath}")


if __name__ == "__main__":
    main()
