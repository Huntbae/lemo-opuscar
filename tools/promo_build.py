"""홍보영상 설계도(promo.spec.json)를 만든다. `cv promo <내용.json>` 이 부른다.

내용 파일(회사명·문구·지표·현장 영상 구간)을 읽어, 네 엔진이 똑같이 재생할 '화면 요소 목록'으로 바꾼다.
  - 요소: 글자(text) · 숫자 세기(counter) · 사각형(rect) · 자라는 막대(bar) · 영상 창(window)
  - 좌표는 화면 비율(0~1, 왼쪽 위 원점), 글자 크기는 720p 기준 픽셀
  - 줄바꿈과 글자 폭은 여기서 지정 글꼴로 재서 정한다(엔진마다 줄이 달라지지 않게)

    python promo_build.py 내용.json --font 본문.ttf --font-bold 굵은.ttf --out a.spec.json [--out b.spec.json ...]
"""
import argparse
import json
import math
import sys
from pathlib import Path

from PIL import ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("content")
ap.add_argument("--font", required=True)
ap.add_argument("--font-bold", default="")
ap.add_argument("--out", action="append", required=True)
ap.add_argument("--aspect", type=float, default=16 / 9)
a = ap.parse_args()

content_path = Path(a.content).resolve()
C = json.loads(content_path.read_text(encoding="utf8"))
ASPECT = a.aspect
W720 = 720 * ASPECT  # 720p 기준 화면 가로 픽셀

NAVY, BLUE, ORANGE, GRAY, LINE, WHITE, INK = "#44546A", "#4472C4", "#ED7D31", "#7F8794", "#D9DEE6", "#FFFFFF", "#2B3140"
PANEL = "#FFFFFFE8"  # 3D 배경 위에서 글자가 읽히도록 까는 반투명 흰 판(투명도를 못 쓰는 엔진은 불투명으로 그린다)

_fonts = {}


def font(size, bold=False):
    key = (round(size), bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(a.font_bold if (bold and a.font_bold) else a.font, round(size))
    return _fonts[key]


def width(text, size, bold=False):
    """글자 폭(화면 가로에 대한 비율)."""
    return font(size, bold).getlength(text) / W720


def wrap(text, size, max_w, bold=False):
    """띄어쓰기 단위로 줄을 나눈다. max_w는 화면 가로 비율."""
    lines, cur = [], ""
    for word in text.split(" "):
        trial = (cur + " " + word).strip()
        if cur and width(trial, size, bold) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def check_glyphs():
    """지정 글꼴에 없는 글자가 있으면 알려 준다(네모로 찍히는 것을 미리 막는다)."""
    from fontTools.ttLib import TTFont

    cmap = set(TTFont(a.font, lazy=True, fontNumber=0).getBestCmap().keys())
    missing = set()

    def walk(v):
        if isinstance(v, str):
            missing.update(ch for ch in v if ord(ch) > 32 and ord(ch) not in cmap)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for k, x in v.items():
                if k != "file":
                    walk(x)

    walk(C)
    if missing:
        print("경고: 지정 글꼴에 없는 글자 → " + " ".join(sorted(missing)), file=sys.stderr)
    return sorted(missing)


E = []  # 화면 요소(그리는 순서대로)


def add(kind, t0, t1, **k):
    e = dict(type=kind, t0=round(t0, 3), t1=round(t1, 3), anim=k.pop("anim", "fade"), in_dur=k.pop("in_dur", 0.45), out_dur=k.pop("out_dur", 0.3), **k)
    E.append(e)
    return e


def text(t0, t1, s, x, y, size, color=INK, bold=False, align="l", **k):
    return add("text", t0, t1, text=s, x=x, y=y, size=size, color=color, weight="b" if bold else "r", align=align, **k)


def rect(t0, t1, x, y, w, h, color, radius=0, **k):
    return add("rect", t0, t1, x=x, y=y, w=w, h=h, color=color, radius=radius, **k)


def lines_block(t0, t1, s, x, y, size, max_w, color=INK, bold=False, align="l", gap=1.32, **k):
    """여러 줄 글자. y는 첫 줄의 세로 가운데. 다음에 쓸 y를 돌려준다."""
    step = size * gap / 720
    for i, ln in enumerate(wrap(s, size, max_w, bold)):
        text(t0, t1, ln, x, y + i * step, size, color, bold, align, **k)
    return y + len(wrap(s, size, max_w, bold)) * step


def subtitle(t0, t1, s):
    """화면 아래 자막 띠."""
    if not s:
        return
    size = 25
    w = min(0.9, width(s, size) + 0.05)
    rect(t0 + 0.2, t1, 0.5 - w / 2, 0.855, w, 0.066, NAVY, radius=24, anim="fade")
    text(t0 + 0.3, t1, s, 0.5, 0.888, size, WHITE, align="c", anim="fade")


def header(t0, t1):
    text(t0, t1, C["program"], 0.04, 0.065, 17, GRAY, anim="fade")
    text(t0, t1, C["company"], 0.96, 0.065, 18, NAVY, bold=True, align="r", anim="fade")
    rect(t0, t1, 0.04, 0.098, 0.92, 0.003, LINE, anim="fade")


windows, clips_out = [], []
WIN = dict(x=0.37, y=0.15, w=0.59, h=0.59)  # 16:9 영상 창


def footage_section(t0, sec, tag, tag_color):
    """왼쪽에 문구, 오른쪽에 현장 영상 창. 영상 길이만큼 이어진다."""
    dur = sum(c["dur"] for c in sec["clips"])
    t1 = t0 + dur
    rect(t0, t1, 0.025, 0.125, 0.325, 0.66, PANEL, radius=18, role="panel", anim="fade")
    rect(t0 + 0.1, t1, 0.04, 0.155, 0.105, 0.056, tag_color, radius=20, anim="pop")
    text(t0 + 0.2, t1, tag, 0.0925, 0.183, 21, WHITE, bold=True, align="c", anim="fade")
    y = lines_block(t0 + 0.3, t1, sec["headline"], 0.04, 0.275, 33, 0.295, NAVY, bold=True, anim="left")
    y += 0.03
    for i, b in enumerate(sec["bullets"]):
        tb = t0 + 0.8 + i * 0.7
        rect(tb, t1, 0.04, y - 0.009, 0.011, 0.018, ORANGE, anim="pop")
        y = lines_block(tb, t1, b, 0.062, y, 22, 0.275, INK, anim="left") + 0.022
    add("window", t0, t1, **WIN, anim="fade")
    windows.append(dict(t0=t0, t1=t1))
    tc = t0
    for c in sec["clips"]:
        clips_out.append(dict(file=c["file"], start=c["start"], dur=c["dur"], t0=round(tc, 3), **WIN))
        if c.get("label"):
            lw = width(c["label"], 20, True) + 0.035
            rect(tc + 0.15, tc + c["dur"], WIN["x"], 0.772, lw, 0.05, tag_color, radius=16, anim="left")
            text(tc + 0.2, tc + c["dur"], c["label"], WIN["x"] + lw / 2, 0.797, 20, WHITE, bold=True, align="c", anim="fade")
        tc += c["dur"]
    header(t0, t1)
    subtitle(t0, t1, sec.get("caption", ""))
    return t1


sections = []
t = 0.0

# ---- 1. 여는 화면
d = C.get("intro_dur", 5.0)
rect(t, t + d, 0.06, 0.29, 0.66, 0.47, PANEL, radius=22, role="panel", anim="fade")
rect(t + 0.2, t + d, 0.085, 0.345, 0.007, 0.36, ORANGE, anim="pop")
text(t + 0.3, t + d, C["program"], 0.11, 0.37, 23, BLUE, bold=True, anim="left")
text(t + 0.6, t + d, C["company"], 0.108, 0.475, 82, NAVY, bold=True, anim="left")
y = lines_block(t + 1.0, t + d, C["title"], 0.11, 0.60, 31, 0.58, INK, anim="left")
text(t + 1.4, t + d, C.get("intro_sub", ""), 0.11, y + 0.02, 21, GRAY, anim="left")
subtitle(t, t + d, C.get("intro_caption", ""))
sections.append(dict(name="intro", t0=t, t1=t + d))
t += d

# ---- 2. 도입 전
t0 = t
t = footage_section(t, C["before"], "도입 전", NAVY)
sections.append(dict(name="before", t0=t0, t1=t))

# ---- 3. 공정 흐름
F = C["flow"]
d = F.get("dur", 5.5)
header(t, t + d)
rect(t, t + d, 0.1, 0.15, 0.8, 0.13, PANEL, radius=18, role="panel", anim="fade")
text(t + 0.2, t + d, F["headline"], 0.5, 0.215, 37, NAVY, bold=True, align="c", anim="up")
# 가운데 띠(세로 0.30~0.60)는 비워 둔다. 3D 엔진은 그 자리에 라인 모형이, 2D 엔진은 라인 옆모습 그림이 보인다.
n = len(F["steps"])
cw, gap = 0.185, 0.035
x0 = 0.5 - (n * cw + (n - 1) * gap) / 2
for i, s in enumerate(F["steps"]):
    ts = t + 0.7 + i * 0.6
    cx = x0 + i * (cw + gap)
    if i:
        add("bar", ts - 0.3, t + d, x=cx - gap, y=0.682, w=gap, h=0.006, color=ORANGE, in_dur=0.3)
    rect(ts, t + d, cx, 0.62, cw, 0.13, WHITE, radius=16, stroke=BLUE if i < n - 1 else ORANGE, anim="pop", role="card")
    text(ts + 0.1, t + d, f"{i + 1:02d}", cx + cw / 2, 0.654, 18, BLUE if i < n - 1 else ORANGE, bold=True, align="c", anim="fade")
    text(ts + 0.15, t + d, s, cx + cw / 2, 0.708, 24, NAVY, bold=True, align="c", anim="fade")
if F.get("note"):
    nw = width(F["note"], 21, True) + 0.045
    rect(t + 0.7 + n * 0.6, t + d, 0.5 - nw / 2, 0.772, nw, 0.054, ORANGE, radius=20, anim="pop")
    text(t + 0.8 + n * 0.6, t + d, F["note"], 0.5, 0.799, 21, WHITE, bold=True, align="c", anim="fade")
subtitle(t, t + d, F.get("caption", ""))
sections.append(dict(name="flow", t0=t, t1=t + d))
t += d

# ---- 4. 도입 후
t0 = t
t = footage_section(t, C["after"], "도입 후", BLUE)
sections.append(dict(name="after", t0=t0, t1=t))

# ---- 5. 성과 지표
Kp = C["kpi"]
d = Kp.get("dur", 8.0)
header(t, t + d)
rect(t, t + d, 0.05, 0.13, 0.9, 0.66, PANEL, radius=22, role="panel", anim="fade")
text(t + 0.2, t + d, Kp["headline"], 0.5, 0.205, 36, NAVY, bold=True, align="c", anim="up")
m = len(Kp["items"])
cw, gap = 0.26, 0.03
x0 = 0.5 - (m * cw + (m - 1) * gap) / 2
for i, it in enumerate(Kp["items"]):
    tk = t + 0.7 + i * 0.5
    cx = x0 + i * (cw + gap)
    col = ORANGE if it.get("accent") == "orange" else BLUE
    rect(tk, t + d, cx, 0.28, cw, 0.40, WHITE, radius=18, stroke=LINE, anim="up", role="card")
    text(tk + 0.1, t + d, it["label"], cx + cw / 2, 0.335, 24, NAVY, bold=True, align="c", anim="fade")
    add("counter", tk + 0.2, t + d, x=cx + cw / 2, y=0.455, size=70, color=col, weight="b", align="c",
        to=it["value"], decimals=it.get("decimals", 0), prefix=it.get("prefix", ""), suffix=it.get("suffix", "%"), count_dur=1.6, anim="fade", **{"from": 0})
    rect(tk + 0.2, t + d, cx + 0.03, 0.548, cw - 0.06, 0.012, LINE, radius=4, anim="fade")
    add("bar", tk + 0.3, t + d, x=cx + 0.03, y=0.548, w=(cw - 0.06) * min(1.0, abs(it["value"]) / 100), h=0.012, color=col, in_dur=1.5)
    text(tk + 0.5, t + d, it.get("detail", ""), cx + cw / 2, 0.615, 19, GRAY, align="c", anim="fade")
if Kp.get("footnote"):
    text(t + 2.4, t + d, Kp["footnote"], 0.5, 0.735, 16, GRAY, align="c", anim="fade")
subtitle(t, t + d, Kp.get("caption", ""))
sections.append(dict(name="kpi", t0=t, t1=t + d))
t += d

# ---- 6. 닫는 화면
Z = C["closing"]
d = Z.get("dur", 5.5)
rect(t, t + d, 0.14, 0.27, 0.72, 0.50, PANEL, radius=22, role="panel", anim="fade")
y = lines_block(t + 0.3, t + d, Z["line"], 0.5, 0.385, 41, 0.64, NAVY, bold=True, align="c", anim="up")
add("bar", t + 0.8, t + d, x=0.44, y=y - 0.012, w=0.12, h=0.007, color=ORANGE, in_dur=0.6)
text(t + 1.0, t + d, C["company"], 0.5, y + 0.055, 31, BLUE, bold=True, align="c", anim="fade")
for i, cr in enumerate(Z.get("credits", [])):
    text(t + 1.4 + i * 0.3, t + d, cr, 0.5, y + 0.135 + i * 0.047, 19, GRAY, align="c", anim="fade")
subtitle(t, t + d, Z.get("caption", ""))
sections.append(dict(name="closing", t0=t, t1=t + d))
t += d


# =============================================================================== 3D 배경(자동화 라인 모형)
def box(pos, size, color, **k): return dict(k="box", pos=pos, size=size, color=color, **k)
def cyl(pos, r, h, color, axis="y", **k): return dict(k="cyl", pos=pos, r=r, h=h, color=color, axis=axis, **k)
def sph(pos, r, color, **k): return dict(k="sphere", pos=pos, r=r, color=color, **k)


STEEL, DARK, BELT, CRATE, CREAM, GREEN = "#C9CED6", "#2F3238", "#3A3F47", "#2F6FD6", "#EFEBDD", "#3FA672"
parts, groups = [], []
# 볼 피더(부품을 한 줄로 정렬해 내보내는 통)
parts += [cyl([-5.2, 0.45, 0], 0.5, 0.9, CREAM), cyl([-5.2, 1.05, 0], 1.05, 0.34, GREEN), cyl([0, -0.06, 0], 0.9, 0.08, DARK, g="bowl"),
          box([0.45, 0.0, 0.0], [0.28, 0.06, 0.12], DARK, g="bowl"), box([-0.3, 0.0, 0.5], [0.28, 0.06, 0.12], DARK, g="bowl", yaw=1.0), box([-0.2, 0.0, -0.55], [0.28, 0.06, 0.12], DARK, g="bowl", yaw=2.2)]
groups.append(dict(name="bowl", pivot=[-5.2, 1.27, 0], anim="spin", speed=0.9))
# 컨베이어
parts += [box([-0.6, 0.86, 0], [7.4, 0.12, 0.7], STEEL), box([-0.6, 0.93, 0], [7.3, 0.03, 0.5], BELT)]
for x in (-3.8, -1.6, 0.6, 2.6):
    parts += [box([x, 0.4, 0.28], [0.1, 0.8, 0.1], STEEL), box([x, 0.4, -0.28], [0.1, 0.8, 0.1], STEEL)]
for i in range(9):  # 벨트 위를 흘러가는 부품
    name = f"part{i}"
    parts.append(box([0, 0, 0], [0.3, 0.07, 0.2], DARK, g=name))
    groups.append(dict(name=name, pivot=[0, 0.98, 0], anim="convey", x_from=-4.2, x_to=3.0, speed=0.9, phase=i * 0.8))
# 비전 검사부(문형 틀 + 카메라 + 돔 조명)
parts += [box([0.2, 1.5, 0.55], [0.1, 1.9, 0.1], STEEL), box([0.2, 1.5, -0.55], [0.1, 1.9, 0.1], STEEL), box([0.2, 2.45, 0], [0.12, 0.1, 1.2], STEEL),
          box([0.2, 2.2, 0], [0.22, 0.4, 0.22], DARK), sph([0.2, 1.62, 0], 0.42, DARK, squash=0.6), cyl([0.2, 1.47, 0], 0.3, 0.03, "#DFF3FF", emit=1.4)]
# 협동로봇 2대와 적재 팔레트
for n, (bx, bz, ph) in enumerate([(3.9, 0.95, 0.0), (3.9, -0.95, math.pi)]):
    g1, g2 = f"armA{n}", f"armB{n}"
    parts += [cyl([bx, 0.5, bz], 0.2, 1.0, CREAM), cyl([bx, 1.04, bz], 0.24, 0.1, STEEL), sph([bx, 1.16, bz], 0.17, ORANGE),
              cyl([0, 0.55, 0], 0.09, 1.1, "#F4F3EF", g=g1), sph([0, 1.1, 0], 0.14, ORANGE, g=g1),
              cyl([0.42, 1.1, 0], 0.075, 0.85, "#F4F3EF", axis="x", g=g1), sph([0.85, 1.1, 0], 0.11, ORANGE, g=g1), box([0.85, 0.92, 0], [0.2, 0.24, 0.16], DARK, g=g1)]
    groups.append(dict(name=g1, pivot=[bx, 1.16, bz], anim="sway", amp=0.9, speed=1.3, phase=ph))
parts += [box([6.0, 0.08, 0], [1.6, 0.16, 1.9], "#3B3F45")]
for i, (cx, cy, cz) in enumerate([(5.6, 0.36, -0.5), (6.4, 0.36, -0.5), (5.6, 0.36, 0.5), (6.4, 0.36, 0.5), (5.6, 0.78, -0.5), (6.4, 0.78, -0.5), (5.6, 0.78, 0.5)]):
    parts.append(box([cx, cy, cz], [0.72, 0.4, 0.9], CRATE))
parts += [box([-6.9, 0.3, 1.3], [0.72, 0.4, 0.9], CRATE), box([-6.9, 0.3, -0.2], [0.72, 0.4, 0.9], CRATE), box([-6.9, 0.72, -0.2], [0.72, 0.4, 0.9], CRATE)]

spec = dict(
    version=1, duration=round(t, 3), aspect=ASPECT,
    colors=dict(navy=NAVY, blue=BLUE, orange=ORANGE, gray=GRAY, line=LINE, white=WHITE, ink=INK, bg="#F3F5F8", floor="#E4E8EE"),
    sections=sections, elements=E, clips=clips_out, window=WIN,
    side_view=dict(center_y=0.435, span=16.5, show={"intro": 0.55, "flow": 1.0, "closing": 0.55}),
    line3d=dict(parts=parts, groups=groups, camera=dict(target=[0.3, 1.0, 0], radius=15.5, height=6.2, fov=30, sweep=[-0.55, 0.55])),
    missing_glyphs=check_glyphs(),
    # 엔진마다 글자 크기 단위가 달라, 기준 문구의 폭(글자 크기 1에 대한 비율)을 함께 넘겨 맞추게 한다.
    font_ref=dict(text="가나다라ABC123", r=font(1000).getlength("가나다라ABC123") / 1000, b=font(1000, True).getlength("가나다라ABC123") / 1000),
)
out_text = json.dumps(spec, ensure_ascii=False, separators=(",", ":"))
for o in a.out:
    Path(o).parent.mkdir(parents=True, exist_ok=True)
    Path(o).write_text(out_text, encoding="utf8")
print(json.dumps(dict(duration=spec["duration"], elements=len(E), clips=len(clips_out), missing=spec["missing_glyphs"]), ensure_ascii=False))
