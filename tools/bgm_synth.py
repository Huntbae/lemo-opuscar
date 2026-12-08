"""배경음악을 코드로 합성한다(외부 음원·서비스 없이, numpy만 사용).

    python bgm_synth.py --style calm  --dur 180 --out bgm_calm.wav     # 잔잔한 패드와 아르페지오(박자 악기 없음)
    python bgm_synth.py --style pulse --dur 180 --out bgm_pulse.wav    # 같은 화성에 가벼운 리듬과 베이스를 더한 것

직접 만든 소리라 저작권·이용 조건을 따질 음원이 없다. 홍보·설명 영상의 말소리 뒤에 깔기 좋게
중음역을 비우고 부드러운 음색만 썼다. 화성은 라장조 I–V–vi–IV 와 그 변형을 40초 주기로 돈다.
"""
import argparse
import wave

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--style", choices=["calm", "pulse"], default="calm")
ap.add_argument("--dur", type=float, default=180.0)
ap.add_argument("--out", required=True)
ap.add_argument("--bpm", type=float, default=96.0)
ap.add_argument("--seed", type=int, default=7)
a = ap.parse_args()

SR = 48000
N = int(a.dur * SR)
rng = np.random.default_rng(a.seed)
beat = 60.0 / a.bpm
bar = beat * 4
CHORD_LEN = bar * 2  # 화음 하나가 두 마디


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


# 화음(미디 음 번호): 맨 앞이 베이스
D, A, Bm, G = [38, 57, 62, 66], [33, 57, 61, 64], [35, 54, 62, 66], [31, 55, 59, 62]
CYCLE = [D, A, Bm, G, Bm, G, D, A]
n_chords = int(np.ceil(a.dur / CHORD_LEN)) + 1
L = np.zeros(N + SR * 4)
R = np.zeros(N + SR * 4)


def add(buf_l, buf_r, t0, x, pan=0.0, gain=1.0):
    """x를 t0초 자리에 더한다. pan: -1 왼쪽 ~ 1 오른쪽."""
    i = int(t0 * SR)
    if i >= len(buf_l):
        return
    x = x[: len(buf_l) - i]
    buf_l[i: i + len(x)] += x * gain * np.sqrt((1 - pan) / 2)
    buf_r[i: i + len(x)] += x * gain * np.sqrt((1 + pan) / 2)


def env_adsr(n, attack, release):
    e = np.ones(n)
    na, nr = min(n, int(attack * SR)), min(n, int(release * SR))
    e[:na] = np.sin(np.linspace(0, np.pi / 2, na)) ** 2
    e[n - nr:] *= np.cos(np.linspace(0, np.pi / 2, nr)) ** 2
    return e


def pad_note(freq, dur, detune):
    """느리게 차오르는 부드러운 패드 음."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for k in range(1, 7):
        amp = 1.0 / k ** 1.7
        x += amp * (np.sin(2 * np.pi * freq * k * (1 + detune) * t + k) + np.sin(2 * np.pi * freq * k * (1 - detune) * t + 2 * k))
    return x * env_adsr(n, 1.1, 1.6) * 0.5


def pluck(freq, dur=0.9, bright=0.35):
    """맑게 튕기는 음."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * freq * t) + bright * np.sin(2 * np.pi * freq * 2 * t) * np.exp(-t * 9) + 0.12 * np.sin(2 * np.pi * freq * 3 * t) * np.exp(-t * 14)
    e = np.exp(-t * 4.2)
    e[: int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))
    return x * e


def bass_note(freq, dur, attack=0.05):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(2 * np.pi * freq * 2 * t)
    return x * env_adsr(n, attack, min(0.4, dur * 0.4))


def kick():
    n = int(0.32 * SR)
    t = np.arange(n) / SR
    f = 46 + 70 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 11)


def hat():
    n = int(0.05 * SR)
    x = rng.standard_normal(n)
    x = np.diff(x, prepend=0.0)  # 높은 소리만 남긴다
    return x * np.exp(-np.arange(n) / SR * 90) * 0.5


def section_gain(t, start, end, fade=4.0):
    """t초에서 이 악기가 얼마나 들리는가(구간 안 1, 가장자리에서 천천히)."""
    return float(np.clip(min((t - start) / fade, (end - t) / fade), 0, 1))


pulse = a.style == "pulse"
T = a.dur
mid0, mid1 = T * 0.52, T * 0.52 + CHORD_LEN * 2  # 가운데에서 잠시 비우는 구간
ARP = [[1, 2, 3, 2, 1, 3, 2, 3], [1, 3, 2, 3, 1, 2, 3, 2], [2, 1, 3, 1, 2, 3, 1, 3]]

pl, pr = np.zeros_like(L), np.zeros_like(R)  # 패드
al, ar = np.zeros_like(L), np.zeros_like(R)  # 아르페지오
bl, br = np.zeros_like(L), np.zeros_like(R)  # 베이스
dl, dr = np.zeros_like(L), np.zeros_like(R)  # 리듬

for c in range(n_chords):
    t0 = c * CHORD_LEN
    if t0 >= T:
        break
    chord = CYCLE[c % len(CYCLE)]
    # 패드: 화음이 바뀔 때 겹치며 넘어간다
    for j, m in enumerate(chord[1:]):
        add(pl, pr, max(0.0, t0 - 0.6), pad_note(hz(m), CHORD_LEN + 1.8, 0.0018 + 0.0006 * j), pan=(-0.5, 0.0, 0.5)[j], gain=0.20)
    add(pl, pr, max(0.0, t0 - 0.6), pad_note(hz(chord[0] + 12), CHORD_LEN + 1.8, 0.001), gain=0.16)
    # 아르페지오: 8분음표, 한 옥타브 위. 가운데 구간과 처음·끝에서는 쉰다.
    g_arp = section_gain(t0, 9.0, T - 12.0) * (1 - section_gain(t0 + CHORD_LEN / 2, mid0 - 1, mid1 + 1, 2.0) * 0.75)
    if g_arp > 0.02:
        pat = ARP[(c // 2) % len(ARP)]
        for k in range(16):
            if not pulse and k % 2 == 1 and (c % 4) < 2:
                continue  # 잔잔한 판은 앞 절반에서 4분음표만
            m = chord[pat[k % 8]] + 12
            if k % 8 == 7 and c % 2 == 1:
                m += 12
            add(al, ar, t0 + k * beat / 2, pluck(hz(m)), pan=0.55 if k % 2 else -0.55, gain=0.11 * g_arp * (1.0 if k % 4 == 0 else 0.78))
    # 베이스
    g_bass = section_gain(t0, 19.0, T - 10.0) * (1 - section_gain(t0 + CHORD_LEN / 2, mid0 - 1, mid1 + 1, 2.0))
    if g_bass > 0.02:
        if pulse:
            for k in range(8):
                add(bl, br, t0 + k * beat, bass_note(hz(chord[0]), beat * 0.9, 0.02), gain=0.30 * g_bass * (1.0 if k % 2 == 0 else 0.7))
        else:
            add(bl, br, t0, bass_note(hz(chord[0]), CHORD_LEN, 0.4), gain=0.26 * g_bass)
    # 리듬(pulse 판만): 부드러운 킥과 작은 하이햇
    if pulse:
        g_drum = section_gain(t0, 29.0, T - 14.0) * (1 - section_gain(t0 + CHORD_LEN / 2, mid0 - 1, mid1 + 1, 2.0))
        if g_drum > 0.02:
            for k in range(8):
                if k % 2 == 0:
                    add(dl, dr, t0 + k * beat, kick(), gain=0.42 * g_drum)
                add(dl, dr, t0 + k * beat + beat / 2, hat(), pan=0.25, gain=0.10 * g_drum)
                if k % 4 == 3:
                    add(dl, dr, t0 + k * beat + beat * 0.75, hat(), pan=-0.3, gain=0.06 * g_drum)

# 아르페지오에 메아리(점 8분음표)를 준다
d = int(beat * 0.75 * SR)
for buf_a, buf_b in ((al, ar), (ar, al)):
    echo = np.zeros_like(buf_a)
    echo[d:] = buf_a[:-d] * 0.38
    echo[2 * d:] += buf_a[: -2 * d] * 0.16
    buf_b += echo


def reverb(x, seconds, seed):
    """잔향: 점점 잦아드는 잡음을 울림 삼아 한 번에 합성곱한다."""
    m = int(seconds * SR)
    ir = np.random.default_rng(seed).standard_normal(m) * np.exp(-np.arange(m) / SR * (6.9 / seconds))
    ir[: int(0.012 * SR)] = 0
    ir /= np.sqrt(np.sum(ir * ir))
    size = 1 << int(np.ceil(np.log2(len(x) + m)))
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[: len(x)]


wet_l = reverb(pl * 0.9 + al * 0.8, 2.6, 11) * 0.42
wet_r = reverb(pr * 0.9 + ar * 0.8, 2.6, 23) * 0.42
L = pl + al + bl + dl + wet_l
R = pr + ar + br + dr + wet_r
L, R = L[:N], R[:N]
fi, fo = int(2.5 * SR), int(6.0 * SR)
for ch in (L, R):
    ch[:fi] *= np.linspace(0, 1, fi) ** 2
    ch[-fo:] *= np.linspace(1, 0, fo) ** 2
peak = max(np.abs(L).max(), np.abs(R).max())
L, R = L / peak * 0.8, R / peak * 0.8
pcm = (np.stack([L, R], axis=1) * 32767).astype(np.int16)
with wave.open(a.out, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
rms = float(np.sqrt(np.mean((L * L + R * R) / 2)))
print(f"{a.style}  {a.dur:.0f}초  평균 크기 {20 * np.log10(rms):.1f} dBFS  → {a.out}")
