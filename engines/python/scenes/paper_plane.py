"""샘플 장면 — 종이비행기 (Python 손그림풍)

네 엔진이 같은 장면을 그린다: 하늘, 구름, 언덕, 점선 궤적을 남기며 나는 종이비행기.
Python 판의 특징은 '손으로 그린 듯 떨리는 선'과 연필 빗금, 종이 질감이다.

    cv render python paper_plane --draft
"""
import math

from cvkit import Movie, bezier, ease, palette, path_points

movie = Movie()

FLIGHT = [(0.06, 0.72), (0.34, 0.98), (0.50, 0.08), (0.93, 0.27)]  # 비행 경로(3차 베지어)
TRAIL = path_points(FLIGHT, 120)
ROAD = path_points([(0.44, 1.03), (0.60, 0.93), (0.36, 0.90), (0.50, 0.835)], 40)  # 오솔길
CLOUDS = [(0.20, 0.27, 62, 11), (0.60, 0.17, 78, 23), (0.86, 0.45, 50, 37)]  # x, y, 크기, 씨앗


def hill(base, amp, freq, phase, n=60):
    top = [(i / (n - 1), base + amp * math.sin(i / (n - 1) * freq + phase)) for i in range(n)]
    return top, top + [(1.02, 1.02), (-0.02, 1.02)]


def plane_shape(pos, angle, size):
    """종이비행기를 이루는 다각형 둘(밝은 면, 그늘진 면)."""
    aspect = movie.width / movie.height
    c, s = math.cos(angle), math.sin(angle)

    def tr(x, y):
        return (pos[0] + (x * c - y * s) * size, pos[1] + (x * s + y * c) * size * aspect)

    top = [tr(1.0, 0.0), tr(-1.0, -0.55), tr(-0.55, 0.0)]
    bottom = [tr(1.0, 0.0), tr(-0.55, 0.0), tr(-0.85, 0.42)]
    fold = [tr(1.0, 0.0), tr(-0.55, 0.0)]
    return top, bottom, fold


for f in movie.frames():
    t, d = f.t, movie.duration

    # 하늘과 해
    f.gradient(palette.sky_top, palette.sky_bottom)
    f.circle((0.12, 0.17), 46, palette.sun)
    f.line([(0.12 + 0.052 * math.cos(a), 0.17 + 0.092 * math.sin(a)) for a in [i / 40 * math.tau for i in range(41)]], width=3, color="#e6b93a", wobble=1.6, salt=1)

    # 구름: 천천히 오른쪽으로 흐른다
    for x, y, r, seed in CLOUDS:
        cx = x + 0.012 * t
        f.blob((cx, y + 0.012), r, palette.cloud_shade, salt=seed)
        f.blob((cx, y), r, palette.cloud, salt=seed, outline=palette.ink, outline_width=2.5)

    # 먼 언덕, 가까운 언덕
    top, poly = hill(0.70, 0.035, 5.0, 0.6)
    f.polygon(poly, palette.hill_far)
    f.line(top, width=3, wobble=1.4, salt=2)
    top, poly = hill(0.82, 0.045, 3.2, 2.4)
    f.polygon(poly, palette.hill_near)
    f.hatch(poly, color="#3f8a3c", spacing=16, width=1.6, salt=3)
    f.line(top, width=3.5, wobble=1.6, salt=4)

    # 오솔길
    f.line(ROAD, width=14, color=palette.path, wobble=0.6, salt=5)

    # 비행: 앞 0.4초는 대기, 끝 0.4초 전에 도착
    u = ease.in_out(ease.window(t, 0.4, d - 0.4))
    pos = bezier(*FLIGHT, u)
    ahead = bezier(*FLIGHT, min(1.0, u + 0.01))
    behind = bezier(*FLIGHT, max(0.0, u - 0.01))
    angle = math.atan2((ahead[1] - behind[1]) / (movie.width / movie.height), ahead[0] - behind[0])

    f.dashed(TRAIL, width=4.5, color=palette.trail, upto=max(0.0, u - 0.035), wobble=1.2, salt=6)

    bob = 0.006 * math.sin(t * 6.0)
    top, bottom, fold = plane_shape((pos[0], pos[1] + bob), angle, 0.058)
    f.polygon(bottom, palette.plane_shade)
    f.polygon(top, palette.plane)
    f.line(top, width=3, wobble=1.0, salt=7, closed=True)
    f.line(bottom, width=3, wobble=1.0, salt=8, closed=True)
    f.line(fold, width=2.5, wobble=0.8, salt=9)
