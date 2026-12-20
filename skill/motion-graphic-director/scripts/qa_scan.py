#!/usr/bin/env python3
"""완성된 MP4를 사람이 보기 전에 기계로 먼저 거른다(표준 라이브러리 + ffmpeg).

  python3 qa_scan.py out.mp4 [--seconds 15] [--fps 60] [--loop] [--max-hold 1.5]

통과·실패로 답하는 관문:
  1. 길이      : --seconds 를 주면 실제 길이가 그 값과 한 프레임 이내로 같은가
  2. 프레임 수 : 프레임 수 = 길이 × fps 인가(--fps 를 주면 그 값과도 비교)
  3. 한 프레임 튐: 앞뒤 프레임은 서로 비슷한데 그 사이 한 장만 다른 곳이 없는가
  4. 멈춤      : 화면이 완전히 멈춘 구간이 --max-hold 초(기본 1.5)를 넘지 않는가
  5. 멈춤 합계 : 완전히 멈춘 시간의 합. 기본은 알려 주기만 하고, --max-frozen N 을 주면 30초당 N초를 넘을 때 실패로 본다
                 (런칭 영상처럼 계속 움직여야 하는 작업은 --max-frozen 1 정도가 엄격한 기준이다)
  6. 첫 프레임 : 첫 프레임이 빈 화면(단색)에 가깝지 않은가
  7. 이음매    : --loop 일 때 마지막 프레임 → 첫 프레임의 변화가 평소 움직임 수준인가

의도한 컷이나 섬광은 3번에 걸릴 수 있다. 걸린 시각의 프레임을 뽑아 직접 보고 판단한다:
  ffmpeg -ss <시각> -i out.mp4 -frames:v 1 check.jpg
판정은 영상을 160×90 흑백으로 줄여 프레임 사이의 평균 밝기 차이(0~255)로 한다.
"""
import argparse, json, subprocess, sys

W, H = 160, 90


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                          "-show_entries", "stream=nb_read_frames,r_frame_rate:format=duration", "-of", "json", path],
                         capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    num, den = j["streams"][0]["r_frame_rate"].split("/")
    return int(j["streams"][0]["nb_read_frames"]), float(num) / float(den), float(j["format"]["duration"])


def frames(path):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={W}:{H},format=gray", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    n = W * H
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield b
    p.wait()


def diff(a, b):
    try:
        import numpy as np
        return float(np.abs(np.frombuffer(a, np.uint8).astype(np.int16) - np.frombuffer(b, np.uint8)).mean())
    except ImportError:
        return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--seconds", type=float)
    ap.add_argument("--fps", type=float)
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--max-hold", type=float, default=1.5)
    ap.add_argument("--max-frozen", type=float, default=None, help="30초당 허용하는 멈춘 시간의 합(초). 주지 않으면 알려 주기만 한다")
    a = ap.parse_args()

    n, fps, dur = probe(a.video)
    fr = list(frames(a.video))
    d1 = [diff(fr[i], fr[i + 1]) for i in range(len(fr) - 1)]            # 이웃 프레임
    d2 = [diff(fr[i], fr[i + 2]) for i in range(len(fr) - 2)]            # 한 장 건너
    moving = sorted(x for x in d1 if x > 0.02)
    typical = moving[len(moving) // 2] if moving else 0.0

    # 한 프레임 튐: i+1 이 양옆과 모두 크게 다른데, 양옆끼리는 비슷하다
    pops = [i + 1 for i in range(len(d2))
            if min(d1[i], d1[i + 1]) > max(2.0, 6 * typical) and d2[i] < 0.5 * min(d1[i], d1[i + 1])]
    # 멈춤: 변화가 거의 없는 프레임이 이어지는 가장 긴 구간
    longest, run, start, best_start = 0, 0, 0, 0
    for i, x in enumerate(d1):
        if x < 0.02:
            if run == 0:
                start = i
            run += 1
            if run > longest:
                longest, best_start = run, start
        else:
            run = 0
    hold = longest / fps
    frozen = sum(1 for x in d1 if x < 0.02) / fps
    f0 = fr[0] if fr else b""
    mean0 = sum(f0) / max(1, len(f0)); spread0 = (sum((v - mean0) ** 2 for v in f0) / max(1, len(f0))) ** 0.5
    seam = diff(fr[-1], fr[0]) if fr else 0.0
    one = 1.0 / fps

    gates = [("길이", a.seconds is None or abs(dur - a.seconds) <= one + 1e-6,
              f"{dur:.3f}초" + (f" (요청 {a.seconds}초)" if a.seconds else "")),
             ("프레임 수", abs(n - dur * fps) <= 1 and (a.fps is None or abs(fps - a.fps) < 0.01),
              f"{n}장, {fps:g}fps"),
             ("한 프레임 튐", not pops,
              "없음" if not pops else "의심 " + ", ".join(f"{i / fps:.3f}초" for i in pops[:12]) + (" …" if len(pops) > 12 else "")),
             ("멈춤", hold <= a.max_hold, f"가장 긴 멈춤 {hold:.2f}초 (시작 {best_start / fps:.2f}초, 기준 {a.max_hold}초)"),
             ("멈춤 합계", a.max_frozen is None or frozen <= a.max_frozen * dur / 30 + 1e-9,
              f"{frozen:.2f}초, 전체의 {100 * frozen / max(dur, 1e-9):.0f}%" + ("" if a.max_frozen is None else f" (기준 30초당 {a.max_frozen:g}초 → {a.max_frozen * dur / 30:.2f}초)")),
             ("첫 프레임", spread0 >= 2.0, f"밝기 퍼짐 {spread0:.1f} (2.0 미만이면 빈 화면으로 본다)")]
    if a.loop:
        gates.append(("이음매", seam <= max(1.0, 3 * typical), f"끝→처음 변화 {seam:.2f} (평소 움직임 {typical:.2f})"))
    ok = True
    for name, passed, note in gates:
        ok &= passed
        tag = "참고" if (name == "멈춤 합계" and a.max_frozen is None) else ("통과" if passed else "실패")
        print(f"[{tag}] {name}: {note}")
    print("모두 통과" if ok else "실패한 관문이 있습니다. 해당 시각의 프레임을 뽑아 확인하세요.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
