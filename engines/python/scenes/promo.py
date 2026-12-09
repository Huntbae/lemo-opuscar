"""홍보영상 틀 (Python 손그림풍) — 설계도(promo.spec.json)를 연필 선·빗금·종이 질감으로 재생한다.

공정 라인 모형은 손그림풍 3D(cvkit.sketch3d)로 그린다. 카메라가 구간에 따라 움직이고, 공정 설명 구간에서는
설비마다 다가가 안내선으로 짚어 준다. 내용 파일에 "python_view": "side" 를 적으면 예전처럼 옆모습 그림으로 그린다.

설계도는 `cv promo <내용.json>` 이 만든다. 회사가 바뀌어도 이 파일은 그대로 두고 내용 파일만 바꾼다.
현장 영상은 여기서 그리지 않는다. 영상 창의 틀만 그리고, 실제 영상은 cv promo가 나중에 그 자리에 얹는다.

    cv promo 내용.json --only python          (한 장만: cv still python promo --t 8 --duration <길이>)
"""
import json
import math
import os
from pathlib import Path

from PIL import Image

from cvkit import Movie, hex_rgb
from cvkit.sketch3d import Sketch3D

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
        return (0.5 + (x - SIDE.get("origin_x", 0.3)) * u, base_y - y * u * aspect)

    half = SIDE["span"] / 2 - 0.2
    f.line([P(SIDE.get("origin_x", 0.3) - half, 0), P(SIDE.get("origin_x", 0.3) + half, 0)], width=2.2, color=mix(INK, alpha), wobble=1.5, salt=7000)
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

V3 = spec.get("view3d", {})
USE_3D = V3.get("mode") == "3d" and bool(V3.get("camera"))
SHADOW_K = (0.41, -0.53)  # 높이 1당 그림자가 바닥에서 밀리는 양(x, z)


def lerp(a, b, u):
    return a + (b - a) * u


def keyed(keys, t):
    """[시각, 값] 목록에서 지금 값(직선 보간)."""
    if not keys or t <= keys[0][0]:
        return keys[0][1] if keys else 0.0
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t0 <= t < t1:
            return lerp(v0, v1, (t - t0) / (t1 - t0)) if t1 > t0 else v1
    return keys[-1][1]


def camera_at(t):
    """카메라 열쇠 장면 사이를 부드럽게 잇는다."""
    ks = V3["camera"]
    if t <= ks[0]["t"]:
        k = ks[0]
        return dict(target=k["target"], az=k["az"], el=k["el"], radius=k["radius"], center=k["center"])
    for k0, k1 in zip(ks, ks[1:]):
        if k0["t"] <= t < k1["t"]:
            u = (t - k0["t"]) / (k1["t"] - k0["t"]) if k1["t"] > k0["t"] else 1.0
            u = u * u * (3 - 2 * u)
            return dict(target=[lerp(a, b, u) for a, b in zip(k0["target"], k1["target"])], az=lerp(k0["az"], k1["az"], u), el=lerp(k0["el"], k1["el"], u),
                        radius=lerp(k0["radius"], k1["radius"], u), center=[lerp(a, b, u) for a, b in zip(k0["center"], k1["center"])])
    k = ks[-1]
    return dict(target=k["target"], az=k["az"], el=k["el"], radius=k["radius"], center=k["center"])


def group_xf(g, t):
    """묶음의 지금 변환 (세로축 회전각, 위치). 지금 보이지 않는 묶음이면 None."""
    px, py, pz = g["pivot"]
    a = 0.0
    kind = g["anim"]
    if kind == "convey":
        px = g["x_from"] + (g["phase"] + g["speed"] * t) % (g["x_to"] - g["x_from"])
    elif kind == "sway":
        a = g.get("yaw0", 0.0) + g["amp"] * math.sin(t * g["speed"] + g.get("phase", 0.0))
    elif kind == "spin":
        a = t * g["speed"]
    elif kind == "slide":  # 실린더처럼 앞뒤로 오간다
        k = g["amp"] * (0.5 + 0.5 * math.sin(t * g["speed"]))
        px, py, pz = px + g["axis"][0] * k, py + g["axis"][1] * k, pz + g["axis"][2] * k
    elif kind == "blink":
        if (t * g["speed"]) % 1.0 > g.get("duty", 0.5):
            return None
    elif kind == "fill":  # 상자가 차례로 쌓이고, 다 차면 잠시 뒤 비워진다
        step = (t % g["period"]) / g["period"] * (g["count"] + g.get("keep", 2))
        if g["order"] >= step:
            return None
    return (a, (px, py, pz))


def hull(pts):
    """볼록 껍질(그림자 윤곽)."""
    pts = sorted(set((round(x, 4), round(y, 4)) for x, y in pts))
    if len(pts) < 3:
        return pts

    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 0:
                out.pop()
            out.append(p)
        return out

    lo, hi = half(pts), half(reversed(pts))
    return lo[:-1] + hi[:-1]


def shadow_of(part):
    """움직이지 않는 상자·원기둥이 바닥에 떨어뜨리는 그림자 윤곽 [(x, z), ...]."""
    x, y, z = part["pos"]
    if part["k"] == "box":
        w, h, d = part["size"]
        if max(w, d) < 0.25:
            return None
        c, s_ = math.cos(part.get("yaw", 0.0)), math.sin(part.get("yaw", 0.0))
        base = [(x + (ax * w / 2) * c + (az * d / 2) * s_, z - (ax * w / 2) * s_ + (az * d / 2) * c) for ax, az in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    elif part["k"] == "cyl" and part.get("axis", "y") == "y":
        h = part["h"]
        if part["r"] < 0.15:
            return None
        base = [(x + part["r"] * math.cos(k * math.tau / 10), z + part["r"] * math.sin(k * math.tau / 10)) for k in range(10)]
    else:
        return None
    y0, y1 = max(0.0, y - h / 2), y + h / 2
    return hull([(px + SHADOW_K[0] * yy, pz + SHADOW_K[1] * yy) for px, pz in base for yy in (y0, y1)])


SHADOWS = [sh for sh in (shadow_of(p) for p in L3["parts"] if not p.get("g") and not p.get("emit")) if sh] if USE_3D else []


PLATES = os.environ.get("CV_PLATES", "")


def plate_image(index):
    """이 프레임의 실사풍 배경판(없으면 None). `cv promo --real3d` 가 Blender로 만들어 둔다."""
    if not PLATES:
        return None
    path = os.path.join(PLATES, f"plate_{index:05d}.jpg")
    if not os.path.exists(path):
        return None
    return Image.open(path).convert("RGB").resize((movie._sw, movie._sh), Image.LANCZOS)


def draw_3d(f, t, alpha):
    """라인 모형을 손그림풍 3D로 그린다. 그린 장면(점 투영에 쓴다)을 돌려준다."""
    cam = camera_at(t)
    s3 = Sketch3D(f, target=cam["target"], az=cam["az"], el=cam["el"], radius=cam["radius"], fov=V3.get("fov", 30), center=cam["center"], alpha=alpha, paper=PAPER, ink=INK)
    fl = V3["floor"]
    s3.floor(fl["x0"], fl["x1"], fl["z0"], fl["z1"], "#ece5d6")
    for sh in SHADOWS:
        s3.patch(sh, "#d8cfbb", hatch=0.55)
    for part in L3["parts"]:
        g = GROUPS.get(part.get("g"))
        xf = None
        if g:
            xf = group_xf(g, t)
            if xf is None:
                continue
        emit = bool(part.get("emit"))
        if part["k"] == "box":
            s3.box(part["pos"], part["size"], part["color"], yaw=part.get("yaw", 0.0), xf=xf, emit=emit)
        elif part["k"] == "cyl":
            s3.cyl(part["pos"], part["r"], part["h"], part["color"], axis=part.get("axis", "y"), xf=xf, emit=emit)
        else:
            s3.sphere(part["pos"], part["r"], part["color"], squash=part.get("squash", 1.0), xf=xf, emit=emit)
    return s3


def draw_guides(f, t, s3, alpha):
    """3D 위에 얹는 안내: 설비 번호표와, 설명 판에서 설비를 짚는 선."""
    aspect = movie.width / movie.height
    for n, mk in enumerate(V3.get("markers", [])):
        if not (mk["t0"] <= t < mk["t1"]):
            continue
        x, y, ok = s3.project(mk["anchor"])
        if not ok:
            continue
        pin = clamp01((t - mk["t0"]) / 0.4)
        a = alpha * min(1.0, pin * 1.4) * clamp01((mk["t1"] - t) / 0.3)
        sc = max(0.0, out_back(pin))
        w, h = 0.05 * sc, 0.05 * aspect * 0.62 * sc
        cy = y - 0.075
        f.line([(x, y - 0.012), (x, cy + h / 2)], width=2.0, color=mix(mk["color"], a), wobble=0.6, salt=8200 + n)
        f.circle((x, y - 0.008), 4.0, mix(mk["color"], a))
        if w > 0.004:
            pts = rounded(x - w / 2, cy - h / 2, w, h, 18 * sc)
            f.polygon(pts, mix(mk["color"], a))
            f.line(pts, width=2.0, color=mix(INK, a), wobble=0.8, salt=8300 + n, closed=True)
            if pin > 0.5:
                f.text(mk["text"], (x, cy + 0.001), size=21, color=mix("#FFFFFF", a), anchor="mm", bold=True)
    for n, co in enumerate(V3.get("callouts", [])):
        if not (co["t0"] <= t < co["t1"]):
            continue
        x, y, ok = s3.project(co["anchor"])
        if not ok:
            continue
        grow = out_cubic(clamp01((t - co["t0"]) / 0.5))
        a = alpha * clamp01((co["t1"] - t) / 0.3)
        x0, y0 = co["x"], co["y"]
        elbow = (lerp(x0, x, 0.35), y0)  # 판에서 가로로 조금 나온 뒤 설비를 향해 꺾는다
        path = [(x0, y0), elbow, (x, y)]
        # grow에 맞춰 선을 자른다
        total = math.dist(path[0], path[1]) + math.dist(path[1], path[2])
        want, acc, cut = total * grow, 0.0, [path[0]]
        for p0, p1 in zip(path, path[1:]):
            seg = math.dist(p0, p1)
            if acc + seg <= want:
                cut.append(p1)
                acc += seg
            else:
                u = (want - acc) / seg if seg else 0
                cut.append((lerp(p0[0], p1[0], u), lerp(p0[1], p1[1], u)))
                break
        if len(cut) > 1:
            f.line(cut, width=2.6, color=mix(co["color"], a), wobble=0.7, salt=8500 + n)
        if grow > 0.98:
            f.circle((x, y), 8.0, mix(co["color"], a))
            f.circle((x, y), 4.0, mix("#FFFFFF", a))


for f in movie.frames():
    t = f.t
    f.gradient(PAPER_TOP, PAPER_BOTTOM)
    if USE_3D:
        a3 = keyed(V3["alpha"], t)
        if a3 > 0.02:
            plate = plate_image(f.index)
            if plate is not None:  # Blender로 렌더한 실사풍 배경판을 깔고, 점 투영용 카메라만 만든다
                f.image.paste(Image.blend(f.image, plate, min(1.0, a3)) if a3 < 0.999 else plate)
                cam = camera_at(t)
                s3 = Sketch3D(f, target=cam["target"], az=cam["az"], el=cam["el"], radius=cam["radius"], fov=V3.get("fov", 30), center=cam["center"], alpha=a3, paper=PAPER, ink=INK)
            else:
                s3 = draw_3d(f, t, a3)
            top = max([c[2] for c in V3.get("clip", []) if c[0] <= t < c[1]], default=0.0)
            if top > 0:  # 머리글 자리는 종이로 다시 덮는다
                band = (0, 0, movie._sw, int(top * movie._sh))
                f.image.paste(movie._gradient(PAPER_TOP, PAPER_BOTTOM).crop(band), band)
            draw_guides(f, t, s3, a3)
    else:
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
