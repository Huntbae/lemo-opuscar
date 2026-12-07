"""홍보영상 틀 (Python 손그림풍) — 설계도(promo.spec.json)를 연필 선·빗금·종이 질감으로 재생한다.

설계도는 `cv promo <내용.json>` 이 만든다. 회사가 바뀌어도 이 파일은 그대로 두고 내용 파일만 바꾼다.
현장 영상은 여기서 그리지 않는다. 영상 창의 틀만 그리고, 실제 영상은 cv promo가 나중에 그 자리에 얹는다.

    cv promo 내용.json --only python          (한 장만: cv still python promo --t 8 --duration <길이>)
"""
import json
import math
import os
from pathlib import Path

from cvkit import Movie, hex_rgb

spec = json.loads(Path(os.environ.get("CV_PROMO_SPEC") or Path(__file__).with_name("promo.spec.json")).read_text(encoding="utf8"))
INK = "#2b2b33"
PAPER_TOP, PAPER_BOTTOM = "#f9f6ef", "#f1ebde"
PAPER = hex_rgb("#f5f1e7")

movie = Movie(duration=spec["duration"], boil_hold=5, paper=0.05)
W720 = 720 * movie.width / movie.height  # 720p 기준 화면 가로 픽셀


def clamp01(u):
    return max(0.0, min(1.0, u))


def out_cubic(u):
    return 1 - (1 - u) ** 3


def out_back(u):
    return 1 + 2.70158 * (u - 1) ** 3 + 1.70158 * (u - 1) ** 2


def mix(color, alpha):
    """종이 색과 섞어 흐려지는 효과를 낸다(알파 1이면 원래 색)."""
    r, g, b = hex_rgb(color)
    return tuple(int(p + (c - p) * alpha) for p, c in zip(PAPER, (r, g, b)))


def rounded(x, y, w, h, radius_px, n=5):
    """모서리가 둥근 사각형의 꼭짓점(화면 비율 좌표)."""
    rx, ry = min(radius_px / W720, w / 2), min(radius_px / 720, h / 2)
    if rx <= 0 or ry <= 0:
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    pts = []
    for cx, cy, a0 in ((x + w - rx, y + ry, -math.pi / 2), (x + w - rx, y + h - ry, 0), (x + rx, y + h - ry, math.pi / 2), (x + rx, y + ry, math.pi)):
        pts += [(cx + rx * math.cos(a0 + math.pi / 2 * i / n), cy + ry * math.sin(a0 + math.pi / 2 * i / n)) for i in range(n + 1)]
    return pts


def state(e, t):
    """요소의 지금 상태: (보이는가, 투명도, x 이동, y 이동, 크기 배율, 자람 정도)."""
    if not (e["t0"] <= t < e["t1"]):
        return None
    pin = clamp01((t - e["t0"]) / e["in_dur"])
    alpha = min(1.0, pin * 1.4) * clamp01((e["t1"] - t) / e["out_dur"])
    eased = out_cubic(pin)
    dx = -(1 - eased) * 0.03 if e["anim"] == "left" else 0.0
    dy = (1 - eased) * 0.035 if e["anim"] == "up" else 0.0
    scale = max(0.0, out_back(pin)) if e["anim"] == "pop" else 1.0
    return alpha, dx, dy, scale, eased


ANCHOR = {"l": "lm", "c": "mm", "r": "rm"}
SIDE = spec["side_view"]
L3 = spec["line3d"]
GROUPS = {g["name"]: g for g in L3["groups"]}


def side_alpha(t):
    """라인 옆모습 그림을 보일 구간이면 진하기(0~1), 아니면 0."""
    for sec in spec["sections"]:
        if sec["t0"] <= t < sec["t1"] and sec["name"] in SIDE["show"]:
            edge = min(clamp01((t - sec["t0"]) / 0.5), clamp01((sec["t1"] - t) / 0.4))
            return SIDE["show"][sec["name"]] * edge
    return 0.0


def draw_side_view(f, t, alpha):
    """3D 엔진이 쓰는 라인 모형(상자·원기둥·구)을 옆에서 본 모습으로 그린다. 뒤(z가 작은 것)부터 그린다."""
    u = 1 / SIDE["span"]  # 모형 1단위의 화면 가로 비율
    aspect = movie.width / movie.height
    base_y = SIDE["center_y"] + 1.3 * u * aspect

    def P(x, y):
        return (0.5 + (x - 0.3) * u, base_y - y * u * aspect)

    f.line([P(-7.9, 0), P(8.3, 0)], width=2.2, color=mix(INK, alpha), wobble=1.5, salt=7000)
    drawn = []
    for n, part in enumerate(L3["parts"]):
        x, y, z = part["pos"]
        g = GROUPS.get(part.get("g"))
        if g:
            px, py, pz = g["pivot"]
            if g["anim"] == "convey":
                span = g["x_to"] - g["x_from"]
                px = g["x_from"] + (g["phase"] + g["speed"] * t) % span
            elif g["anim"] == "sway":  # 팔이 좌우로 돈다: 옆에서 보면 길이가 줄었다 늘어난다
                a = g["amp"] * math.sin(t * g["speed"] + g["phase"])
                x, z = x * math.cos(a) + z * math.sin(a), -x * math.sin(a) + z * math.cos(a)
            elif g["anim"] == "spin":
                a = t * g["speed"]
                x, z = x * math.cos(a) + z * math.sin(a), -x * math.sin(a) + z * math.cos(a)
            x, y, z = x + px, y + py, z + pz
        if part["k"] == "box":
            w, h = part["size"][0], part["size"][1]
        elif part["k"] == "cyl":
            w, h = (2 * part["r"], part["h"]) if part.get("axis", "y") == "y" else ((part["h"], 2 * part["r"]) if part.get("axis") == "x" else (2 * part["r"], 2 * part["r"]))
        else:
            w, h = 2 * part["r"], 2 * part["r"] * part.get("squash", 1.0)
        drawn.append((z, n, x, y, w, h, part))
    for z, n, x, y, w, h, part in sorted(drawn):
        if part["k"] == "sphere" or (part["k"] == "cyl" and part.get("axis") == "z"):
            pts = [P(x + w / 2 * math.cos(k / 20 * math.tau), y + h / 2 * math.sin(k / 20 * math.tau)) for k in range(20)]
        else:
            pts = [P(x - w / 2, y - h / 2), P(x + w / 2, y - h / 2), P(x + w / 2, y + h / 2), P(x - w / 2, y + h / 2)]
        f.polygon(pts, mix(part["color"], alpha))
        f.line(pts, width=1.8, color=mix(INK, alpha), wobble=0.9, salt=7100 + n, closed=True)

for f in movie.frames():
    t = f.t
    f.gradient(PAPER_TOP, PAPER_BOTTOM)
    sa = side_alpha(t)
    if sa > 0.02:
        draw_side_view(f, t, sa)
    for i, e in enumerate(spec["elements"]):
        st = state(e, t)
        if st is None:
            continue
        alpha, dx, dy, scale, grow = st
        kind = e["type"]
        if kind in ("text", "counter"):
            s = e.get("text", "")
            if kind == "counter":
                v = e["from"] + (e["to"] - e["from"]) * out_cubic(clamp01((t - e["t0"]) / e["count_dur"]))
                s = f'{e["prefix"]}{v:,.{e["decimals"]}f}{e["suffix"]}'
            if s:
                f.text(s, (e["x"] + dx, e["y"] + dy), size=e["size"], color=mix(e["color"], alpha), anchor=ANCHOR[e["align"]], bold=e["weight"] == "b")
        elif kind in ("rect", "bar"):
            x, y, w, h = e["x"] + dx, e["y"] + dy, e["w"], e["h"]
            if kind == "bar":
                w *= grow
            if scale != 1.0:
                cx, cy = x + w / 2, y + h / 2
                w, h = w * scale, h * scale
                x, y = cx - w / 2, cy - h / 2
            if w <= 0.0005 or h <= 0.0005:
                continue
            thin = h < 0.012 or w < 0.014  # 가는 선·작은 점은 테두리 없이
            pts = rounded(x, y, w, h, e.get("radius", 0) * scale)
            panel = e.get("role") == "panel"
            f.polygon(pts, mix("#fffdf8" if panel else e["color"], alpha))
            if kind == "bar" and not thin:
                f.hatch(pts, color=INK, spacing=7, width=1.0, angle=-30, salt=i)
            if not thin:
                edge = e.get("stroke") or INK
                f.line(pts, width=2.8 if (panel or e.get("role") == "card") else 2.2, color=mix(edge if e.get("stroke") else INK, alpha), wobble=1.2, salt=i, closed=True)
        elif kind == "window":
            # 영상 창: 안쪽은 어둡게 비워 두고(영상이 얹힐 자리) 바깥에 손으로 그린 틀을 두 겹 두른다.
            x, y, w, h = e["x"], e["y"], e["w"], e["h"]
            f.polygon(rounded(x, y, w, h, 0), mix("#20242c", alpha))
            m = 7 / 720
            for k, pad in enumerate((m, m * 2.1)):
                px = pad * 720 / W720
                f.line(rounded(x - px, y - pad, w + 2 * px, h + 2 * pad, 6), width=3.2 - k, color=mix(INK, alpha), wobble=1.6, salt=i * 10 + k, closed=True)
