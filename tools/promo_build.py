"""홍보영상 설계도(promo.spec.json)를 만든다. `cv promo <내용.json>` 이 부른다.

내용 파일(회사명·문구·지표·현장 영상 구간)을 읽어, 네 엔진이 똑같이 재생할 '화면 요소 목록'으로 바꾼다.
  - 요소: 글자(text) · 숫자 세기(counter) · 사각형(rect) · 자라는 막대(bar) · 영상 창(window)
  - 좌표는 화면 비율(0~1, 왼쪽 위 원점), 글자 크기는 720p 기준 픽셀
  - 줄바꿈과 글자 폭은 여기서 지정 글꼴로 재서 정한다(엔진마다 줄이 달라지지 않게)

내용 파일은 두 가지로 쓸 수 있다.
  1) 짧은 틀(약 40초): intro·before·flow·after·kpi·closing 항목을 채운다. (docs/promo-content.example.json)
  2) 긴 틀(2~3분): "sections" 목록에 구간을 순서대로 적는다. (docs/promo-long.example.json)
     구간 종류: intro · cards · footage · flow · tour · compare · list · kpi · closing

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
COLORS = {"navy": NAVY, "blue": BLUE, "orange": ORANGE, "gray": GRAY}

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
    """띄어쓰기 단위로 줄을 나눈다. max_w는 화면 가로 비율. 내용에 줄바꿈(\\n)을 적으면 그 자리에서도 나눈다."""
    lines = []
    for para in str(text).split("\n"):
        cur = ""
        for word in para.split(" "):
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
                if k not in ("file", "pronounce"):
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
    rows = wrap(s, size, max_w, bold)
    for i, ln in enumerate(rows):
        text(t0, t1, ln, x, y + i * step, size, color, bold, align, **k)
    return y + len(rows) * step


def pill(t0, t1, s, x, y, size, color, anim="pop", pad=0.034, h=None, center=False):
    """글자가 든 둥근 띠. x는 왼쪽 끝(center=True면 가운데), y는 세로 가운데. 띠의 폭을 돌려준다."""
    w = width(s, size, True) + pad
    h = h or (size * 2.5 / 720)
    x0 = x - w / 2 if center else x
    rect(t0, t1, x0, y - h / 2, w, h, color, radius=round(h * 720 / 2), anim=anim)
    text(t0 + 0.08, t1, s, x0 + w / 2, y + 0.002, size, WHITE, bold=True, align="c", anim="fade")
    return w


# ------------------------------------------------------------------------------- 자막(낭독 원고를 겸한다)
def captions_of(sec):
    cap = sec.get("caption")
    return [] if not cap else ([cap] if isinstance(cap, str) else [c for c in cap if c])


def speak_time(s):
    """한 문장을 읽는 데 걸리는 시간(초). 초당 약 5자 + 문장 사이 쉼."""
    return len(s.replace(" ", "")) / 5.0 + 0.9


def auto_dur(sec, base):
    """구간 길이. 내용 파일에 dur가 있으면 그 값, 없으면 자막을 읽을 시간에 맞춘다."""
    if "dur" in sec:
        return float(sec["dur"])
    return round(max(base, sum(speak_time(s) for s in captions_of(sec)) + 0.5), 2)


NARRATION = []  # 낭독 원고: 자막 한 줄이 한 문장. 음성 합성과 음성 배치(tools/promo_voice.py · promo_audio.py)가 읽는다.


def spoken(s):
    """자막을 소리 내어 읽을 글로 바꾼다. 내용 파일의 "pronounce": {"13kg": "십삼 킬로그램"} 처럼 적은 것만 바꾼다."""
    for a_, b_ in C.get("pronounce", {}).items():
        s = s.replace(a_, b_)
    return s


def subtitle(t0, t1, s):
    """화면 아래 자막 띠."""
    if not s:
        return
    NARRATION.append(dict(t0=round(t0, 3), t1=round(t1, 3), text=s, say=spoken(s)))
    size = 25
    w = width(s, size) + 0.05
    if w > 0.92:  # 한 줄에 넘치면 글자를 줄여 맞춘다
        size = max(19, int(size * 0.92 / w))
        w = width(s, size) + 0.05
    rect(t0 + 0.2, t1, 0.5 - w / 2, 0.855, w, 0.066, NAVY, radius=24, anim="fade")
    text(t0 + 0.3, t1, s, 0.5, 0.888, size, WHITE, align="c", anim="fade")


def subtitles(t0, t1, sec):
    """자막이 여러 문장이면 한 문장씩 차례로 보여 준다(문장 사이에 짧은 쉼)."""
    caps = captions_of(sec)
    if not caps:
        return
    total = sum(speak_time(s) for s in caps)
    tc = t0
    for i, s in enumerate(caps):
        d = (t1 - t0) * speak_time(s) / total
        subtitle(tc, tc + d - (0.25 if i < len(caps) - 1 else 0), s)
        tc += d


def header(t0, t1):
    text(t0, t1, C["program"], 0.04, 0.065, 17, GRAY, anim="fade")
    text(t0, t1, C["company"], 0.96, 0.065, 18, NAVY, bold=True, align="r", anim="fade")
    rect(t0, t1, 0.04, 0.098, 0.92, 0.003, LINE, anim="fade")


# =============================================================================== 3D 배경(자동화 라인 모형)
def box(pos, size, color, **k): return dict(k="box", pos=pos, size=size, color=color, **k)
def cyl(pos, r, h, color, axis="y", **k): return dict(k="cyl", pos=pos, r=r, h=h, color=color, axis=axis, **k)
def sph(pos, r, color, **k): return dict(k="sphere", pos=pos, r=r, color=color, **k)


STEEL, DARK, BELT, CRATE, CREAM, GREEN = "#C9CED6", "#2F3238", "#3A3F47", "#2F6FD6", "#EFEBDD", "#3FA672"
RED, YELLOW, PALLET, CABINET, LAMP = "#D9534F", "#F2C230", "#3B3F45", "#DDE2EA", "#DFF3FF"
parts, groups = [], []

# 라인 모형은 내용 파일의 "line" 으로 고른다.
#   inspect  (기본) 호퍼·피더·컨베이어·비전/레이저 검사·협동로봇 적재 라인
#   assembly 지그 컨베이어 + 협동로봇 2대(융착·스크류 체결) 조립 셀. 양 끝에서 작업자가 넣고 꺼낸다.
#   weld     산업용 로봇 용접 라인: 용접 셀 5곳(스폿·스터드·CO2) + 언로딩·팔레트 적재. "line_renewed" 에 적은 셀의 로봇에 파란 띠.
LINE_KIND = C.get("line", "inspect")
LOOK3D = {}  # 실사 렌더의 바닥·도장 색 등 현장 분위기(비우면 기본값)
PROPS = []  # 실사 렌더(Blender)가 단순 도형 대신 구체적인 설비를 세울 자리. 다른 엔진은 도형을 그대로 그린다.


def tag(items, pid):
    """이 도형들이 어느 설비(prop)에 속하는지 적어 둔다."""
    for it in items:
        it["prop"] = pid
    return items


def yaw_to(bx_, bz_, tx_, tz_):
    """(bx, bz)에서 (tx, tz)를 바라보는 방향각과 거리(설계도의 회전 규칙: +x가 (cos a, 0, -sin a)로 돈다)."""
    return math.atan2(-(tz_ - bz_), tx_ - bx_), math.hypot(tx_ - bx_, tz_ - bz_)

if LINE_KIND == "inspect":
    # 0) 원자재 상자 더미(라인 앞쪽 왼편)
    parts += [box([-8.3, 0.08, 1.35], [1.6, 0.16, 1.2], PALLET), box([-8.66, 0.36, 1.35], [0.66, 0.4, 0.95], CRATE), box([-7.94, 0.36, 1.35], [0.66, 0.4, 0.95], CRATE),
              box([-8.66, 0.78, 1.35], [0.66, 0.4, 0.95], CRATE)]
    # 1) 호퍼(소재를 쏟아 넣는 통)와 올림 벨트
    HX = -6.6
    hop = []
    for sx_ in (-0.55, 0.55):
        for sz_ in (-0.5, 0.5):
            hop.append(box([HX + sx_, 0.55, sz_], [0.1, 1.1, 0.1], STEEL))
    hop += [box([HX, 0.95, 0], [0.8, 0.3, 0.8], STEEL), box([HX, 1.55, 0], [1.4, 0.9, 1.3], STEEL), box([HX, 2.005, 0], [1.2, 0.03, 1.1], DARK),
            box([HX + 1.05, 1.3, 0], [0.9, 0.08, 0.45], BELT), box([HX + 1.2, 0.62, 0], [0.12, 1.24, 0.12], STEEL)]
    parts += tag(hop, "hopper")
    PROPS.append(dict(id="hopper", kind="hopper", pos=[HX, 0.0, 0.0], size=[1.4, 1.3], top=2.0, outlet=1.02, lift_top=1.66, lift_len=1.1))
    # 2) 볼 피더(부품을 한 줄로 정렬해 내보내는 통)와 직선 피더
    FX = -4.4
    parts += tag([cyl([FX, 0.45, 0], 0.5, 0.9, CREAM), cyl([FX, 1.05, 0], 1.05, 0.34, GREEN)], "bowl")
    PROPS.append(dict(id="bowl", kind="bowlfeeder", pos=[FX, 0.0, 0.0], r=1.05, floor_y=1.25, rim_y=1.48))
    parts += [cyl([0, -0.06, 0], 0.9, 0.08, DARK, g="bowl"),
              box([0.45, 0.0, 0.0], [0.28, 0.06, 0.12], STEEL, g="bowl"), box([-0.3, 0.0, 0.5], [0.28, 0.06, 0.12], STEEL, g="bowl", yaw=1.0), box([-0.2, 0.0, -0.55], [0.28, 0.06, 0.12], STEEL, g="bowl", yaw=2.2),
              box([FX + 1.5, 1.0, 0], [1.0, 0.07, 0.22], STEEL), box([FX + 1.5, 0.48, 0], [0.3, 0.96, 0.3], CREAM)]
    groups.append(dict(name="bowl", pivot=[FX, 1.27, 0], anim="spin", speed=0.9))
    # 3) 컨베이어
    CX0, CX1 = -2.6, 4.0
    conv = [box([(CX0 + CX1) / 2, 0.86, 0], [CX1 - CX0, 0.12, 0.7], STEEL), box([(CX0 + CX1) / 2, 0.935, 0], [CX1 - CX0 - 0.1, 0.03, 0.5], BELT)]
    for x in (-2.2, -0.1, 1.9, 3.7):
        conv += [box([x, 0.4, 0.28], [0.1, 0.8, 0.1], STEEL), box([x, 0.4, -0.28], [0.1, 0.8, 0.1], STEEL)]
    parts += tag(conv, "conveyor")
    PROPS.append(dict(id="conveyor", kind="conveyor", x0=CX0, x1=CX1, z=0.0, top=0.95, width=0.7, legs=[-2.2, -0.1, 1.9, 3.7]))
    for i in range(8):  # 벨트 위를 흘러가는 부품
        name = f"part{i}"
        parts.append(box([0, 0, 0], [0.3, 0.07, 0.2], DARK, g=name))
        groups.append(dict(name=name, pivot=[0, 0.985, 0], anim="convey", x_from=CX0 + 0.1, x_to=CX1 - 0.3, speed=0.9, phase=i * 0.78))
    # 4) 비전 검사부(문형 틀 + 위 카메라 + 돔 조명, 벨트 아래 카메라)
    VX = -0.9
    parts += [box([VX, 1.25, 0.55], [0.1, 2.5, 0.1], STEEL), box([VX, 1.25, -0.55], [0.1, 2.5, 0.1], STEEL), box([VX, 2.45, 0], [0.12, 0.1, 1.2], STEEL),
              box([VX, 2.2, 0], [0.22, 0.4, 0.22], DARK), sph([VX, 1.62, 0], 0.42, DARK, squash=0.6), cyl([VX, 1.47, 0], 0.3, 0.03, LAMP, emit=1.4),
              box([VX, 0.4, 0], [0.24, 0.34, 0.24], DARK), cyl([VX, 0.6, 0], 0.15, 0.04, LAMP, emit=1.4)]
    # 5) 레이저 센서(부품의 탭 모양을 잰다)
    LX = 0.8
    parts += [box([LX, 0.95, 0.56], [0.08, 1.9, 0.08], STEEL), box([LX, 1.82, 0.33], [0.08, 0.08, 0.54], STEEL), box([LX, 1.66, 0.08], [0.2, 0.24, 0.2], YELLOW),
              box([LX, 1.26, 0.08], [0.03, 0.56, 0.03], RED, emit=1.6, g="laser")]
    groups.append(dict(name="laser", pivot=[0, 0, 0], anim="blink", speed=2.4, duty=0.7))
    # 6) 양품·불량 분류(밀어 내는 실린더 + 불량 통)
    SX = 2.3
    parts += [box([SX, 1.03, -0.68], [0.24, 0.2, 0.5], STEEL), box([0, 0, 0], [0.12, 0.1, 0.34], "#B5BBC6", g="push"),
              box([SX, 0.8, 0.56], [0.5, 0.05, 0.42], STEEL), box([SX, 0.28, 1.05], [0.72, 0.46, 0.62], RED)]
    groups.append(dict(name="push", pivot=[SX, 1.03, -0.3], anim="slide", axis=[0, 0, 1], amp=0.1, speed=2.2))
    # 7) 협동로봇 2대
    BX = 4.8
    for n, (bz, ph) in enumerate([(1.05, 0.0), (-1.05, math.pi)]):
        g1 = f"armA{n}"
        parts += [cyl([BX, 0.5, bz], 0.2, 1.0, CREAM), cyl([BX, 1.04, bz], 0.24, 0.1, STEEL)]
        parts += tag([sph([BX, 1.16, bz], 0.17, ORANGE),
                      cyl([0, 0.55, 0], 0.09, 1.1, "#F4F3EF", g=g1), sph([0, 1.1, 0], 0.14, ORANGE, g=g1),
                      cyl([0.42, 1.1, 0], 0.075, 0.85, "#F4F3EF", axis="x", g=g1), sph([0.85, 1.1, 0], 0.11, ORANGE, g=g1), box([0.85, 0.9, 0], [0.22, 0.28, 0.18], DARK, g=g1)], f"cobot{n}")
        groups.append(dict(name=g1, pivot=[BX, 1.16, bz], anim="sway", amp=0.9, speed=1.3, phase=ph))
        a0, r0 = yaw_to(BX, bz, 3.88, 0.0)  # 컨베이어 끝에서 집어
        a1, r1 = yaw_to(BX, bz, 6.42, 0.5 if bz > 0 else -0.5)  # 팔레트 위 상자에 놓는다
        PROPS.append(dict(id=f"cobot{n}", kind="cobot", base=[BX, 1.09, bz], shoulder_y=1.3, l1=0.92, l2=0.88, tool="vacuum", mode="pick", accent=ORANGE,
                          a_from=a0, a_to=a1, r_from=r0, r_to=r1, h_from=1.17, h_to=1.25, phase=ph, carry=[0.36, 0.2, 0.26]))
    # 8) 적재 팔레트(상자가 차례로 쌓인다)
    PX = 6.9
    parts.append(box([PX, 0.08, 0], [1.7, 0.16, 2.0], PALLET))
    n_crate = 0
    for cy in (0.36, 0.78):
        for cz in (-0.5, 0.5):
            for cx in (PX - 0.4, PX + 0.4):
                name = f"crate{n_crate}"
                parts.append(box([cx, cy, cz], [0.72, 0.4, 0.9], CRATE, g=name))
                groups.append(dict(name=name, pivot=[0, 0, 0], anim="fill", order=n_crate, count=8, period=14.0, keep=3))
                n_crate += 1
    # 9) 제어반과 경광등
    parts += tag([box([2.9, 0.9, -2.05], [0.9, 1.8, 0.5], CABINET), box([2.9, 1.32, -1.79], [0.46, 0.3, 0.03], "#6FB7FF", emit=1.2),
                  cyl([3.2, 1.93, -2.05], 0.04, 0.26, STEEL), cyl([3.2, 2.11, -2.05], 0.07, 0.1, RED), cyl([3.2, 2.21, -2.05], 0.07, 0.1, YELLOW), cyl([3.2, 2.31, -2.05], 0.07, 0.1, "#58C776", emit=1.3)], "cabinet")
    PROPS.append(dict(id="cabinet", kind="cabinet", pos=[2.9, 0.0, -2.05], size=[0.9, 1.8, 0.5]))
    # 10) 안전 울타리(뒤쪽과 오른쪽)
    fence = []
    for px_, pz_ in ((3.9, -2.3), (6.0, -2.3), (8.1, -2.3), (8.1, 0.0), (8.1, 2.3)):
        fence.append(box([px_, 0.6, pz_], [0.08, 1.2, 0.08], YELLOW))
    for ry in (0.55, 1.1):
        fence += [box([6.0, ry, -2.3], [4.2, 0.05, 0.05], YELLOW), box([8.1, ry, 0.0], [0.05, 0.05, 4.6], YELLOW)]
    parts += tag(fence, "fence")
    PROPS.append(dict(id="fence", kind="fence", h=1.6, segments=[[[3.9, -2.3], [8.1, -2.3]], [[8.1, -2.3], [8.1, 2.3]]]))

    FLOOR = dict(x0=-9.6, x1=8.9, z0=-3.0, z1=2.7)
    # 공정 위치: 안내선이 가리킬 점(anchor)과 그 공정을 비출 카메라(target·az·el·radius)
    STATIONS = {
        "overview": dict(label="전체 라인", anchor=[0.0, 1.0, 0.0], target=[-0.4, 0.8, 0.0], az=-0.32, el=0.44, radius=24.0),
        "hopper": dict(label="소재 투입", anchor=[HX, 2.05, 0.0], target=[HX - 0.2, 1.0, 0.2], az=-0.62, el=0.40, radius=11.5),
        "feeder": dict(label="피더 정렬", anchor=[FX, 1.3, 0.0], target=[FX + 0.5, 0.9, 0.0], az=-0.2, el=0.55, radius=9.5),
        "vision": dict(label="비전 검사", anchor=[VX, 2.3, 0.0], target=[VX, 1.2, 0.0], az=0.4, el=0.34, radius=10.0),
        "laser": dict(label="레이저 검사", anchor=[LX, 1.7, 0.1], target=[LX, 1.05, 0.0], az=0.18, el=0.40, radius=8.5),
        "sort": dict(label="양불 분류", anchor=[SX, 1.1, -0.3], target=[SX, 0.75, 0.2], az=-0.35, el=0.52, radius=9.0),
        "robot": dict(label="로봇 적재", anchor=[BX, 2.3, 0.0], target=[BX + 0.6, 1.0, 0.0], az=0.5, el=0.42, radius=12.0),
        "pallet": dict(label="팔레트 적재", anchor=[PX, 1.2, 0.0], target=[PX - 0.5, 0.7, 0.0], az=0.62, el=0.48, radius=10.5),
        "panel": dict(label="제어·모니터링", anchor=[2.9, 1.9, -2.05], target=[2.9, 1.0, -1.2], az=-0.15, el=0.40, radius=9.5),
    }

elif LINE_KIND == "assembly":
    JIG, PART, WHITE_ARM, PROFILE = "#2A62C8", "#26282D", "#F4F3EF", "#C9CED6"
    CX0, CX1, TOP = -4.5, 4.5, 0.95

    def jig(g=None, at=(0, 0, 0), done=False):
        """정렬 지그 하나: 파란 받침 + 길쭉한 검은 사출 부품(+ 흰 덧댐, 작업이 끝난 것은 초록 표식)."""
        x, y, z = at
        out = [box([x, y + 0.07, z], [0.74, 0.14, 0.46], JIG, g=g), box([x - 0.24, y + 0.19, z + 0.02], [0.12, 0.1, 0.3], JIG, g=g), box([x + 0.24, y + 0.19, z - 0.02], [0.12, 0.1, 0.3], JIG, g=g),
               box([x, y + 0.27, z], [0.86, 0.06, 0.15], PART, yaw=0.32, g=g), box([x + 0.05, y + 0.305, z], [0.3, 0.02, 0.09], CREAM, yaw=0.32, g=g)]
        if done:
            out.append(box([x - 0.2, y + 0.31, z + 0.06], [0.07, 0.03, 0.07], "#58C776", g=g))
        return out

    def station(x):
        """작업자가 지그를 올리고 내리는 자리: 프로파일 틀 + 받침판 + 업/다운 리프트."""
        out = []
        for sx_ in (-0.6, 0.6):
            for sz_ in (-0.42, 0.42):
                out.append(box([x + sx_, 0.52, sz_], [0.08, 1.04, 0.08], PROFILE))
        out += [box([x, 0.2, 0], [1.28, 0.06, 0.92], PROFILE), box([x, 0.62, -0.42], [1.2, 0.5, 0.03], CABINET), cyl([x, 0.5, 0.05], 0.09, 0.62, "#B5BBC6"), cyl([x, 0.86, 0.05], 0.16, 0.06, PROFILE),
                box([x, TOP - 0.03, 0], [1.3, 0.06, 0.94], PROFILE)]
        return out

    # 0) 투입 대기 소재(상자)와 작업대
    parts += [box([-8.0, 0.08, 1.2], [1.5, 0.16, 1.1], PALLET), box([-8.33, 0.36, 1.2], [0.62, 0.4, 0.9], CRATE), box([-7.67, 0.36, 1.2], [0.62, 0.4, 0.9], CRATE), box([-8.33, 0.78, 1.2], [0.62, 0.4, 0.9], CRATE)]
    # 1) 소재 공급부(정렬 지그 + 업/다운 리프트)
    LX_ = -5.6
    parts += station(LX_) + jig(at=(LX_, TOP, 0))
    # 2) 지그 이송 컨베이어
    conv = [box([(CX0 + CX1) / 2, TOP - 0.09, 0], [CX1 - CX0, 0.12, 0.78], PROFILE), box([(CX0 + CX1) / 2, TOP - 0.015, 0], [CX1 - CX0 - 0.1, 0.03, 0.56], BELT),
            box([(CX0 + CX1) / 2, 0.3, 0], [CX1 - CX0 - 0.4, 0.06, 0.6], PROFILE)]
    for x in (-4.2, -2.1, 0.0, 2.1, 4.2):
        conv += [box([x, 0.43, 0.33], [0.08, 0.86, 0.08], PROFILE), box([x, 0.43, -0.33], [0.08, 0.86, 0.08], PROFILE)]
    parts += tag(conv, "conveyor")
    PROPS.append(dict(id="conveyor", kind="conveyor", x0=CX0, x1=CX1, z=0.0, top=TOP, width=0.78, legs=[-4.2, -2.1, 0.0, 2.1, 4.2], shelf=0.3))
    for i in range(6):  # 컨베이어 위를 흘러가는 지그
        name = f"jig{i}"
        parts += jig(g=name, done=False)
        groups.append(dict(name=name, pivot=[0, TOP, 0], anim="convey", x_from=CX0 + 0.45, x_to=CX1 - 0.45, speed=0.42, phase=i * (CX1 - CX0 - 0.9) / 6))
    # 3) 협동로봇 2대: 1번은 초음파 융착, 2번은 스크류 체결. 컨베이어 뒤 받침대 위에 놓인다.
    RX = (-1.7, 1.7)
    RZ = -1.02
    for n, rx in enumerate(RX):
        g1 = f"arm{n}"
        parts += [box([rx, 0.5, RZ], [0.74, 1.0, 0.7], CABINET), box([rx, 0.55, RZ + 0.355], [0.56, 0.62, 0.02], GREEN), box([rx, 1.03, RZ], [0.8, 0.06, 0.76], PROFILE)]
        arm = [cyl([rx, 1.17, RZ], 0.19, 0.22, WHITE_ARM), sph([rx, 1.36, RZ], 0.17, WHITE_ARM),
               cyl([0, 0.36, 0], 0.085, 0.72, WHITE_ARM, g=g1), sph([0, 0.74, 0], 0.14, WHITE_ARM, g=g1), cyl([0, 0.74, 0], 0.145, 0.05, "#4472C4", g=g1),
               cyl([0.4, 0.74, 0], 0.07, 0.8, WHITE_ARM, axis="x", g=g1), sph([0.8, 0.74, 0], 0.105, WHITE_ARM, g=g1)]
        if n == 0:  # 초음파 융착 혼
            arm += [box([0.8, 0.5, 0], [0.16, 0.36, 0.16], DARK, g=g1), cyl([0.8, 0.24, 0], 0.06, 0.2, PROFILE, g=g1), cyl([0.8, 0.1, 0], 0.03, 0.12, YELLOW, g=g1)]
        else:  # 서보 스크류 드라이버
            arm += [cyl([0.8, 0.46, 0], 0.065, 0.44, DARK, g=g1), cyl([0.8, 0.18, 0], 0.03, 0.2, "#B5BBC6", g=g1), box([0.8, 0.62, 0.11], [0.1, 0.12, 0.08], ORANGE, g=g1)]
        parts += tag(arm, f"cobot{n}")
        groups.append(dict(name=g1, pivot=[rx, 1.36, RZ], anim="sway", yaw0=-math.pi / 2, amp=0.34, speed=1.5, phase=n * 1.7))
        PROPS.append(dict(id=f"cobot{n}", kind="cobot", base=[rx, 1.06, RZ], shoulder_y=1.3, l1=0.66, l2=0.66, tool="horn" if n == 0 else "screw", mode="press", accent="#4472C4",
                          yaw0=-math.pi / 2, amp=0.16, r=abs(RZ), r_var=0.03, h_down=TOP + 0.305, clear=0.2, rate=0.55, phase=n * 1.7))
        # 로봇 작업 자리의 리프트 업·스토퍼(지그를 벨트에서 들어 고정한다)
        parts += [box([rx, 0.62, 0], [0.5, 0.36, 0.5], "#B5BBC6"), box([rx + 0.5, TOP + 0.04, 0.33], [0.08, 0.1, 0.08], YELLOW)]
    # 융착기 본체와 스크류 자동 공급기
    parts += [box([RX[0] - 0.95, 0.6, RZ - 0.1], [0.56, 1.2, 0.5], DARK), box([RX[0] - 0.95, 1.0, RZ + 0.16], [0.36, 0.2, 0.02], "#6FB7FF", emit=1.2),
              box([RX[1] + 0.95, 0.5, RZ - 0.1], [0.5, 1.0, 0.46], CABINET), cyl([RX[1] + 0.95, 1.12, RZ - 0.1], 0.17, 0.24, PROFILE), cyl([RX[1] + 0.95, 1.26, RZ - 0.1], 0.12, 0.04, DARK)]
    # 4) 셀 틀(알루미늄 프로파일)과 작업등
    FZ0, FZ1, FH = -1.75, 0.72, 2.45
    for fx in (-3.3, 0.0, 3.3):
        parts += [box([fx, FH / 2, FZ0], [0.09, FH, 0.09], PROFILE), box([fx, FH - 0.045, (FZ0 + FZ1) / 2], [0.09, 0.09, FZ1 - FZ0], PROFILE)]
    for fx in (-3.3, 3.3):
        parts.append(box([fx, (FH + TOP) / 2 + 0.1, FZ1], [0.09, FH - TOP - 0.2, 0.09], PROFILE))
    for fz in (FZ0, FZ1):
        parts.append(box([0, FH - 0.045, fz], [6.69, 0.09, 0.09], PROFILE))
    parts += [box([-1.65, FH - 0.13, -0.2], [1.5, 0.05, 0.14], LAMP, emit=1.5), box([1.65, FH - 0.13, -0.2], [1.5, 0.05, 0.14], LAMP, emit=1.5)]
    # 5) 제품 배출부(정렬 지그 + 업/다운 리프트)와 검사용 작업등
    UX = 5.6
    parts += station(UX) + jig(at=(UX, TOP, 0), done=True)
    parts += [box([UX, 1.15, -0.5], [0.07, 2.3, 0.07], PROFILE), box([UX, 2.27, -0.1], [0.07, 0.07, 0.86], PROFILE), box([UX, 2.2, 0.05], [0.9, 0.05, 0.16], LAMP, emit=1.6)]
    # 6) 검사·포장 작업대와 양품 상자(차례로 쌓인다)
    PX = 7.6
    parts += [box([PX, 0.84, -0.55], [1.5, 0.06, 0.9], CREAM), box([PX, 0.87, -0.55], [0.8, 0.02, 0.5], "#F4F3EF")]
    for sx_ in (-0.68, 0.68):
        for sz_ in (-0.93, -0.17):
            parts.append(box([PX + sx_, 0.41, sz_], [0.07, 0.82, 0.07], PROFILE))
    parts.append(box([PX, 0.08, 1.25], [1.6, 0.16, 1.2], PALLET))
    n_crate = 0
    for cy in (0.36, 0.78):
        for cx in (PX - 0.37, PX + 0.37):
            name = f"crate{n_crate}"
            parts.append(box([cx, cy, 1.25], [0.66, 0.4, 0.95], CRATE, g=name))
            groups.append(dict(name=name, pivot=[0, 0, 0], anim="fill", order=n_crate, count=4, period=12.0, keep=2))
            n_crate += 1
    # 7) 조작반과 경광등
    parts += tag([box([0.0, 0.9, -2.45], [0.9, 1.8, 0.45], CABINET), box([0.0, 1.32, -2.215], [0.46, 0.3, 0.03], "#6FB7FF", emit=1.2),
                  cyl([0.3, 1.93, -2.45], 0.04, 0.26, PROFILE), cyl([0.3, 2.11, -2.45], 0.07, 0.1, RED), cyl([0.3, 2.21, -2.45], 0.07, 0.1, YELLOW), cyl([0.3, 2.31, -2.45], 0.07, 0.1, "#58C776", emit=1.3)], "cabinet")
    PROPS.append(dict(id="cabinet", kind="cabinet", pos=[0.0, 0.0, -2.45], size=[0.9, 1.8, 0.45]))

    FLOOR = dict(x0=-9.6, x1=8.9, z0=-3.2, z1=2.7)
    STATIONS = {
        "overview": dict(label="전체 라인", anchor=[0.0, 1.0, 0.0], target=[-0.2, 0.9, 0.0], az=-0.32, el=0.44, radius=24.0),
        "load": dict(label="소재 공급", anchor=[LX_, TOP + 0.34, 0.0], target=[LX_ - 0.5, 0.9, 0.3], az=-0.58, el=0.42, radius=10.5),
        "convey": dict(label="지그 이송", anchor=[-3.6, TOP + 0.3, 0.0], target=[-3.4, 0.9, 0.0], az=-0.22, el=0.52, radius=9.5),
        "weld": dict(label="초음파 융착", anchor=[RX[0], 1.5, -0.25], target=[RX[0], 1.2, -0.3], az=0.38, el=0.36, radius=9.0),
        "screw": dict(label="스크류 체결", anchor=[RX[1], 1.5, -0.25], target=[RX[1], 1.2, -0.3], az=-0.34, el=0.36, radius=9.0),
        "unload": dict(label="제품 배출", anchor=[UX, TOP + 0.34, 0.0], target=[UX + 0.2, 0.95, 0.1], az=0.46, el=0.42, radius=10.0),
        "pack": dict(label="검사·적재", anchor=[PX, 0.95, -0.5], target=[PX - 0.5, 0.7, 0.3], az=0.6, el=0.48, radius=10.5),
        "panel": dict(label="조작반", anchor=[0.0, 1.9, -2.45], target=[0.0, 1.0, -1.4], az=-0.15, el=0.40, radius=9.5),
    }
elif LINE_KIND == "weld":
    ROBOT, SHEET, COPPER, JIGBASE, TAG = "#E8642C", "#D5D9DE", "#B87333", "#5B6470", "#4472C4"
    WX = [-6.6, -3.9, -1.2, 1.5, 4.2]  # 용접 셀 다섯 곳(메인 조립 · 스폿 · 스터드 · 보강 · 최종)
    WNAME = ["main", "spot", "stud", "respot", "final"]
    RENEW = set(C.get("line_renewed", ["spot", "stud", "respot"]))  # 새로 넣은(재제조) 로봇: 받침에 파란 띠를 두른다
    JZ, RZ = 0.45, -1.1
    HEAVY = C.get("line_style") == "heavy"  # 대형 로봇 용접 라인의 현장 모습: 받침대 위 대형 로봇, 틀형 그리퍼, 낮은 노란 울타리, 철제 적재대
    if HEAVY:
        LOOK3D.update(floor=["#66796E", "#8A9A8F"], floor_rough=[0.34, 0.62], robot="#DD7A22", worn=True)
    def robot(cx, name, tool, phase, amp=0.3):
        """6축 산업용 로봇: 받침 + 몸통 + 어깨, 팔(묶음)은 지그 쪽을 향해 좌우로 조금씩 움직인다."""
        g1 = "arm_" + name
        out = [box([cx, 0.11, RZ], [0.8, 0.22, 0.8], DARK), cyl([cx, 0.5, RZ], 0.3, 0.56, ROBOT), sph([cx, 0.86, RZ], 0.27, ROBOT)]
        if name in RENEW:
            out += [cyl([cx, 0.27, RZ], 0.42, 0.1, TAG), cyl([cx, 0.8, RZ], 0.315, 0.07, TAG)]
        out += [cyl([0, 0.5, 0], 0.13, 1.0, ROBOT, g=g1), sph([0, 1.02, 0], 0.2, ROBOT, g=g1), box([-0.18, 0.9, 0], [0.22, 0.3, 0.3], DARK, g=g1),
                cyl([0.56, 1.02, 0], 0.11, 1.12, ROBOT, axis="x", g=g1), sph([1.12, 1.02, 0], 0.15, DARK, g=g1)]
        if tool == "spot":  # 스폿 건: 집게 모양 몸체 + 구리 전극
            out += [box([1.12, 0.72, 0], [0.2, 0.5, 0.34], DARK, g=g1), box([1.12, 0.44, 0.13], [0.1, 0.2, 0.08], JIGBASE, g=g1), cyl([1.12, 0.36, 0], 0.04, 0.24, COPPER, g=g1)]
        elif tool == "stud":  # 스터드 건
            out += [cyl([1.12, 0.66, 0], 0.085, 0.56, DARK, g=g1), cyl([1.12, 0.33, 0], 0.035, 0.14, "#B5BBC6", g=g1), box([1.12, 0.8, 0.13], [0.12, 0.16, 0.1], YELLOW, g=g1)]
        elif tool == "co2":  # CO2 용접 토치
            out += [cyl([1.12, 0.7, 0], 0.06, 0.5, DARK, g=g1), cyl([1.12, 0.4, 0], 0.03, 0.2, COPPER, g=g1), cyl([1.0, 0.9, 0], 0.035, 0.3, DARK, axis="x", g=g1)]
        else:  # 핸들링 그리퍼(판을 잡고 있다)
            out += [box([1.12, 0.78, 0], [0.12, 0.3, 0.12], DARK, g=g1), box([1.12, 0.62, 0], [0.9, 0.05, 0.7], JIGBASE, g=g1), box([1.12, 0.55, 0], [1.0, 0.04, 0.78], SHEET, g=g1)]
        groups.append(dict(name=g1, pivot=[cx, 0.86, RZ], anim="sway", yaw0=-math.pi / 2, amp=amp, speed=1.25, phase=phase))
        grip = tool == "grip"
        rp = dict(id="robot_" + name, kind="robot6", base=[cx, 0.0, RZ], shoulder_y=0.86, l1=1.15 if grip else 0.95, l2=1.25 if grip else 1.0,
                  tool=tool, mode="grip" if grip else "weld", yaw0=-math.pi / 2, amp=amp, phase=phase, renewed=name in RENEW, reach_z=JZ, hump=not grip)
        if HEAVY:
            rp.update(heavy=True, riser=0.28, shoulder_y=0.98, l1=1.3 if grip else 1.12, l2=1.42 if grip else 1.18, color="white" if grip else "orange", tool="frame" if grip else tool)
        PROPS.append(rp)
        return tag(out, "robot_" + name)

    def jig(cx, hump=True):
        """용접 지그: 받침 + 윗판 + 노란 클램프 + 은색 차체 판."""
        out = [box([cx, 0.3, JZ], [1.5, 0.6, 1.05], JIGBASE), box([cx, 0.64, JZ], [1.7, 0.08, 1.2], STEEL), box([cx, 0.725, JZ], [1.36, 0.05, 0.94], SHEET)]
        if hump:
            out.append(box([cx, 0.79, JZ], [1.36, 0.1, 0.26], SHEET))
        for sx_ in (-0.76, 0.76):
            for sz_ in (-0.5, 0.5):
                out.append(box([cx + sx_, 0.79, JZ + sz_], [0.12, 0.22, 0.12], YELLOW))
        pid = f"jig_{cx:+.1f}"
        PROPS.append(dict(id=pid, kind="weldjig", pos=[cx, 0.0, JZ], size=[1.7, 1.2], hump=hump, heavy=HEAVY))
        return tag(out, pid)

    # 0) 소물 부품 공급 선반
    parts += [box([-8.75, 0.75, 1.0], [0.08, 1.5, 0.08], STEEL), box([-7.85, 0.75, 1.0], [0.08, 1.5, 0.08], STEEL), box([-8.75, 0.75, 1.7], [0.08, 1.5, 0.08], STEEL), box([-7.85, 0.75, 1.7], [0.08, 1.5, 0.08], STEEL),
              box([-8.3, 0.45, 1.35], [1.0, 0.05, 0.8], STEEL), box([-8.3, 1.0, 1.35], [1.0, 0.05, 0.8], STEEL),
              box([-8.52, 0.63, 1.35], [0.4, 0.3, 0.6], CRATE), box([-8.08, 0.63, 1.35], [0.4, 0.3, 0.6], CRATE), box([-8.3, 1.18, 1.35], [0.4, 0.3, 0.6], CRATE)]
    # 1~5) 용접 셀: 로봇 + 지그 + 용접 불꽃
    tools_ = ["spot", "spot", "stud", "spot", "co2"]
    for i, (cx, name) in enumerate(zip(WX, WNAME)):
        parts += jig(cx) + robot(cx, name, tools_[i], phase=i * 1.3)
        sp = f"spark_{name}"
        parts += tag([sph([cx + (0.1 if i % 2 else -0.1), 0.9, JZ - 0.38], 0.07, "#BFE4FF" if tools_[i] == "co2" else "#FFE9A8", emit=2.4, g=sp)], "robot_" + name)
        groups.append(dict(name=sp, pivot=[0, 0, 0], anim="blink", speed=1.7 + 0.23 * i, duty=0.32))
    # 셀 사이 이송 레일과 로딩/언로딩 장치(판을 실은 대차가 오간다)
    parts.append(box([(WX[0] + WX[-1]) / 2, 0.2, JZ + 0.72], [WX[-1] - WX[0] + 1.6, 0.08, 0.16], STEEL))
    for k, cx in enumerate((WX[1], WX[2])):
        gname = f"loader{k}"
        parts += [box([cx - 1.35, 0.5, JZ], [0.9, 0.08, 0.7], STEEL), box([cx - 1.35, 0.25, JZ], [0.14, 0.5, 0.14], JIGBASE),
                  box([0, 0, 0], [0.56, 0.1, 0.8], JIGBASE, g=gname), box([0, 0.08, 0], [0.5, 0.05, 0.74], SHEET, g=gname)]
        groups.append(dict(name=gname, pivot=[cx - 1.55, 0.6, JZ], anim="slide", axis=[1, 0, 0], amp=0.4, speed=1.1 + 0.3 * k))
    # 스터드 볼트 공급기
    parts += [box([WX[2] + 0.95, 0.45, RZ - 0.05], [0.44, 0.9, 0.44], CABINET), cyl([WX[2] + 0.95, 1.0, RZ - 0.05], 0.2, 0.2, STEEL), cyl([WX[2] + 0.95, 1.11, RZ - 0.05], 0.15, 0.03, DARK)]
    # 6) 언로딩 · 검사 · 팔레트 적재
    UX, PX = 6.6, 8.1
    parts += jig(UX, hump=False) + robot(UX, "unload", "grip", phase=2.1, amp=0.42)
    parts += [box([UX - 0.55, 0.86, JZ + 0.5], [0.1, 0.24, 0.1], TAG), box([UX + 0.55, 0.86, JZ + 0.5], [0.1, 0.24, 0.1], TAG), box([UX, 0.86, JZ - 0.5], [0.1, 0.24, 0.1], TAG)]  # 치수·사양 확인 센서
    rack = [box([PX, 0.08, JZ], [1.2, 0.16, 1.5], PALLET), box([PX - 0.55, 0.75, JZ - 0.7], [0.07, 1.2, 0.07], CRATE), box([PX + 0.55, 0.75, JZ - 0.7], [0.07, 1.2, 0.07], CRATE),
            box([PX - 0.55, 0.75, JZ + 0.7], [0.07, 1.2, 0.07], CRATE), box([PX + 0.55, 0.75, JZ + 0.7], [0.07, 1.2, 0.07], CRATE), box([PX, 1.33, JZ - 0.7], [1.17, 0.07, 0.07], CRATE), box([PX, 1.33, JZ + 0.7], [1.17, 0.07, 0.07], CRATE)]
    if HEAVY:  # 출하용 철제 적재대(스틸리지). 안에 세워 싣는 완성품은 아래 fill 묶음이 차례로 채운다.
        parts += tag(rack, "stillage_out")
        PROPS.append(dict(id="stillage_out", kind="stillage", pos=[PX, 0.0, JZ], size=[1.4, 1.36, 1.7], fill=0))
    else:
        parts += rack
    for k in range(6):  # 세워서 싣는 완성품(차례로 찬다)
        name = f"sheet{k}"
        parts.append(box([PX - 0.4 + k * 0.16, 0.72, JZ], [0.05, 1.05, 1.22], SHEET, g=name))
        groups.append(dict(name=name, pivot=[0, 0, 0], anim="fill", order=k, count=6, period=13.0, keep=2))
    # 7) 제어반 · 조작반 · 경광등
    for cx in (WX[1] - 1.35, WX[3] + 1.35):
        pid = f"cab_{cx:+.1f}"
        parts += tag([box([cx, 0.95, -2.75], [0.9, 1.9, 0.5], CABINET), box([cx, 1.4, -2.49], [0.44, 0.28, 0.03], "#6FB7FF", emit=1.2),
                      cyl([cx + 0.3, 2.03, -2.75], 0.04, 0.26, STEEL), cyl([cx + 0.3, 2.21, -2.75], 0.07, 0.1, RED), cyl([cx + 0.3, 2.31, -2.75], 0.07, 0.1, YELLOW), cyl([cx + 0.3, 2.41, -2.75], 0.07, 0.1, "#58C776", emit=1.3)], pid)
        PROPS.append(dict(id=pid, kind="cabinet", pos=[cx, 0.0, -2.75], size=[0.9, 1.9, 0.5]))
    parts += [box([WX[0] - 1.3, 0.55, 1.75], [0.08, 1.1, 0.08], STEEL), box([WX[0] - 1.3, 1.2, 1.75], [0.5, 0.36, 0.12], CABINET), box([WX[0] - 1.3, 1.2, 1.815], [0.34, 0.22, 0.01], "#6FB7FF", emit=1.2)]
    # 8) 안전 울타리(뒤쪽 전체와 양 끝), 앞쪽 광전 센서 기둥
    FX0, FX1, FZ = -7.9, 7.5, -2.2
    nfp = 8
    fence = []
    for k in range(nfp + 1):
        fence.append(box([FX0 + (FX1 - FX0) * k / nfp, 0.7, FZ], [0.08, 1.4, 0.08], YELLOW))
    for ry in (0.45, 0.9, 1.35):
        fence.append(box([(FX0 + FX1) / 2, ry, FZ], [FX1 - FX0, 0.05, 0.05], YELLOW))
    for fx in (FX0, FX1):
        fence += [box([fx, 0.7, FZ / 2 - 0.2], [0.05, 0.05, abs(FZ) - 0.4], YELLOW), box([fx, 1.35, FZ / 2 - 0.2], [0.05, 0.05, abs(FZ) - 0.4], YELLOW), box([fx, 0.7, -0.4], [0.08, 1.4, 0.08], YELLOW)]
    parts += tag(fence, "fence")
    PROPS.append(dict(id="fence", kind="fence", h=1.25 if HEAVY else 1.9, style="yellow" if HEAVY else "mesh", segments=[[[FX0, FZ], [FX1, FZ]], [[FX0, FZ], [FX0, -0.4]], [[FX1, FZ], [FX1, -0.4]]]))
    if HEAVY:
        # 울타리 뒤 부품 적재대 두 줄과 라인 앞 양 끝의 적재대(현장의 빽빽한 느낌). 배경판에서만 보인다.
        k = 0
        for bz, xs in ((-3.6, (-8.4, -6.3, -4.3, -0.4, 1.6, 5.7, 7.7)), (-5.6, (-9.4, -7.4, -3.2, -1.2, 0.9, 3.0, 6.6, 8.7)), (-7.4, (-8.0, -5.6, -2.0, 2.2, 4.6, 7.4))):
            for bx_ in xs:
                k += 1
                PROPS.append(dict(id=f"stillage_bg{k}", kind="stillage", pos=[bx_, 0.0, bz], size=[1.7, 1.9 + 0.3 * (k % 3), 1.2], fill=[0.9, 0.55, 0.3, 0.75][k % 4], yaw=[0.0, 0.04, -0.05][k % 3], lite=True))
        PROPS.append(dict(id="stillage_in", kind="stillage", pos=[-9.0, 0.0, -0.9], size=[1.3, 2.0, 1.6], fill=0.7, yaw=math.pi / 2))
    for cx in (WX[0] - 1.35, WX[2] - 1.35, WX[4] + 1.2):
        parts += [box([cx, 0.6, 1.55], [0.09, 1.2, 0.09], YELLOW), box([cx, 1.0, 1.5], [0.05, 0.3, 0.02], RED, emit=1.0)]

    FLOOR = dict(x0=-9.6, x1=9.1, z0=-3.4, z1=2.7)
    STATIONS = {"overview": dict(label="전체 라인", anchor=[0.0, 1.0, 0.0], target=[0.0, 0.9, -0.1], az=-0.32, el=0.40 if HEAVY else 0.44, radius=25.0)}
    EL, RAD = (0.27, 9.4) if HEAVY else (0.38, 10.5)  # 현장 모습에서는 사람 눈높이에 가깝게 낮추어 뒤쪽 적재대와 벽까지 보이게 한다
    for i, (cx, name) in enumerate(zip(WX, WNAME)):
        STATIONS[name] = dict(label=name, anchor=[cx, 1.9 if HEAVY else 1.55, RZ + 0.75], target=[cx + (0.25 if i % 2 else -0.25), 1.15 if HEAVY else 1.0, -0.2], az=(-0.36 if i % 2 else 0.34) if HEAVY else (0.36 if i % 2 else -0.4), el=EL, radius=RAD)
    STATIONS["pallet"] = dict(label="언로딩·적재", anchor=[UX + 0.6, 1.9 if HEAVY else 1.5, JZ], target=[UX + 0.6, 1.1 if HEAVY else 0.9, 0.0], az=0.5, el=0.3 if HEAVY else 0.42, radius=10.6 if HEAVY else 11.5)
    STATIONS["panel"] = dict(label="제어반", anchor=[WX[1] - 1.35, 2.0, -2.75], target=[WX[1] - 1.35, 1.0, -1.6], az=-0.15, el=0.40, radius=10.0)
else:
    sys.exit(f'알 수 없는 라인 모형: {LINE_KIND} (쓸 수 있는 모형: inspect · assembly · weld)')

# 3D 화면 진행표: 구간마다 3D 모형을 얼마나 진하게 보일지와 카메라 열쇠 장면을 적는다(Python 손그림 3D가 따른다).
SHOW3D, CAM_KEYS, CALLOUTS, MARKERS = [], [], [], []
DEFAULT_CENTER = [0.5, 0.48]


def pose(name="overview", **over):
    s = STATIONS[name]
    p = dict(target=list(s["target"]), az=s["az"], el=s["el"], radius=s["radius"], center=list(DEFAULT_CENTER))
    p.update(over)
    return p


def stage(t0, t1, alpha, p0=None, p1=None, top=0.106):
    """이 구간에서 3D 모형을 alpha 진하기로 보이고, 카메라를 p0에서 p1로 천천히 옮긴다. top 위쪽(머리글 자리)에는 모형을 그리지 않는다."""
    SHOW3D.append(dict(t0=round(t0, 3), t1=round(t1, 3), alpha=alpha, top=top))
    if alpha > 0 and p0:
        CAM_KEYS.append(dict(t=round(t0, 3), **p0))
        CAM_KEYS.append(dict(t=round(t1, 3), **(p1 or p0)))


# =============================================================================== 구간
windows, clips_out, sections = [], [], []
WIN = dict(x=0.37, y=0.15, w=0.59, h=0.59)  # 16:9 영상 창
_drift = [0]


def drift_pose(center=None, radius=None, el=None):
    """전체 라인을 비추며 조금씩 도는 카메라. 구간이 바뀔 때마다 방향을 번갈아 준다."""
    _drift[0] += 1
    a0, a1 = (-0.5, -0.28) if _drift[0] % 2 else (0.28, 0.5)
    over = {}
    if center:
        over["center"] = list(center)
    if radius:
        over["radius"] = radius
    if el:
        over["el"] = el
    return pose("overview", az=a0, **over), pose("overview", az=a1, **over)


def sec_intro(t, sec):
    d = float(sec.get("dur", C.get("intro_dur", 5.0)))
    rect(t, t + d, 0.06, 0.29, 0.66, 0.47, PANEL, radius=22, role="panel", anim="fade")
    rect(t + 0.2, t + d, 0.085, 0.345, 0.007, 0.36, ORANGE, anim="pop")
    text(t + 0.3, t + d, C["program"], 0.11, 0.37, 23, BLUE, bold=True, anim="left")
    text(t + 0.6, t + d, C["company"], 0.108, 0.475, 82, NAVY, bold=True, anim="left")
    y = lines_block(t + 1.0, t + d, sec.get("title", C.get("title", "")), 0.11, 0.60, 31, 0.58, INK, anim="left")
    text(t + 1.4, t + d, sec.get("sub", C.get("intro_sub", "")), 0.11, y + 0.02, 21, GRAY, anim="left")
    subtitles(t, t + d, dict(caption=sec.get("caption", C.get("intro_caption", ""))))
    stage(t, t + d, 0.55, *drift_pose(center=[0.56, 0.5], radius=22.0), top=0.0)
    return t + d


def sec_footage(t0, sec):
    """왼쪽에 문구, 오른쪽에 현장 영상 창. 영상 길이만큼 이어진다."""
    tag, tag_color = sec.get("tag", ""), COLORS.get(sec.get("color", "navy"), NAVY)
    dur = sum(c["dur"] for c in sec["clips"])
    t1 = t0 + dur
    rect(t0, t1, 0.025, 0.125, 0.325, 0.66, PANEL, radius=18, role="panel", anim="fade")
    if tag:
        tw = max(0.105, width(tag, 21, True) + 0.04)
        rect(t0 + 0.1, t1, 0.04, 0.155, tw, 0.056, tag_color, radius=20, anim="pop")
        text(t0 + 0.2, t1, tag, 0.04 + tw / 2, 0.183, 21, WHITE, bold=True, align="c", anim="fade")
    y = lines_block(t0 + 0.3, t1, sec["headline"], 0.04, 0.275, 33, 0.295, NAVY, bold=True, anim="left")
    y += 0.03
    bullets = sec.get("bullets", [])
    gap_t = min(0.7, max(0.35, (dur * 0.5) / max(1, len(bullets))))
    for i, b in enumerate(bullets):
        tb = t0 + 0.8 + i * gap_t
        rect(tb, t1, 0.04, y - 0.009, 0.011, 0.018, ORANGE, anim="pop")
        y = lines_block(tb, t1, b, 0.062, y, 22, 0.275, INK, anim="left") + 0.022
    add("window", t0, t1, **WIN, anim="fade")
    windows.append(dict(t0=t0, t1=t1))
    tc = t0
    for c in sec["clips"]:
        clips_out.append(dict(file=c["file"], start=c["start"], dur=c["dur"], t0=round(tc, 3), **({"crop": c["crop"]} if c.get("crop") else {}), **WIN))
        if c.get("label"):
            lw = width(c["label"], 20, True) + 0.035
            rect(tc + 0.15, tc + c["dur"], WIN["x"], 0.772, lw, 0.05, tag_color, radius=16, anim="left")
            text(tc + 0.2, tc + c["dur"], c["label"], WIN["x"] + lw / 2, 0.797, 20, WHITE, bold=True, align="c", anim="fade")
        tc += c["dur"]
    header(t0, t1)
    if any(c.get("caption") for c in sec["clips"]):
        # 영상 구간마다 자막을 따로 적었으면 그 구간에 맞춰 보여 준다. 자막이 없는 구간에서는 앞 자막이 이어진다.
        spans, tc = [], t0
        for c in sec["clips"]:
            if c.get("caption"):
                spans.append([tc, tc + c["dur"], c["caption"]])
            elif spans:
                spans[-1][1] = tc + c["dur"]
            tc += c["dur"]
        for i, (ta, tb, s) in enumerate(spans):
            subtitle(ta, tb - (0.25 if i < len(spans) - 1 else 0), s)
    else:
        subtitles(t0, t1, sec)
    stage(t0, t1, 0.0)
    return t1


def sec_flow(t, sec):
    d = auto_dur(sec, 5.5)
    header(t, t + d)
    rect(t, t + d, 0.1, 0.15, 0.8, 0.13, PANEL, radius=18, role="panel", anim="fade")
    text(t + 0.2, t + d, sec["headline"], 0.5, 0.215, 37, NAVY, bold=True, align="c", anim="up")
    # 가운데 띠(세로 0.30~0.60)는 비워 둔다. 그 자리에 라인 모형이 보인다.
    steps = sec["steps"]
    n = len(steps)
    gap = 0.035 if n <= 4 else 0.02
    cw = min(0.185, (0.9 - (n - 1) * gap) / n)
    x0 = 0.5 - (n * cw + (n - 1) * gap) / 2
    size = 24 if n <= 4 else 21
    for i, s in enumerate(steps):
        ts = t + 0.7 + i * 0.6
        cx = x0 + i * (cw + gap)
        if i:
            add("bar", ts - 0.3, t + d, x=cx - gap, y=0.682, w=gap, h=0.006, color=ORANGE, in_dur=0.3)
        rect(ts, t + d, cx, 0.62, cw, 0.13, WHITE, radius=16, stroke=BLUE if i < n - 1 else ORANGE, anim="pop", role="card")
        text(ts + 0.1, t + d, f"{i + 1:02d}", cx + cw / 2, 0.654, 18, BLUE if i < n - 1 else ORANGE, bold=True, align="c", anim="fade")
        text(ts + 0.15, t + d, s, cx + cw / 2, 0.708, size, NAVY, bold=True, align="c", anim="fade")
    if sec.get("note"):
        nw = width(sec["note"], 21, True) + 0.045
        rect(t + 0.7 + n * 0.6, t + d, 0.5 - nw / 2, 0.772, nw, 0.054, ORANGE, radius=20, anim="pop")
        text(t + 0.8 + n * 0.6, t + d, sec["note"], 0.5, 0.799, 21, WHITE, bold=True, align="c", anim="fade")
    subtitles(t, t + d, sec)
    stage(t, t + d, 1.0, pose("overview", az=-0.42, el=0.33, radius=29.0, center=[0.5, 0.41]), pose("overview", az=-0.22, el=0.33, radius=29.0, center=[0.5, 0.41]))
    return t + d


def sec_cards(t, sec):
    """제목 아래에 카드 2~4장을 나란히 놓는다(기업 소개, 사업 개요, 추진 체계 등)."""
    cards = sec["cards"]
    d = auto_dur(sec, 5.0 + 1.2 * len(cards))
    header(t, t + d)
    rect(t, t + d, 0.05, 0.13, 0.9, 0.66, PANEL, radius=22, role="panel", anim="fade")
    text(t + 0.2, t + d, sec["headline"], 0.5, 0.205, 35, NAVY, bold=True, align="c", anim="up")
    if sec.get("lead"):
        text(t + 0.5, t + d, sec["lead"], 0.5, 0.262, 21, GRAY, align="c", anim="fade")
    m = len(cards)
    gap = 0.025
    cw = min(0.4, (0.84 - (m - 1) * gap) / m)
    x0 = 0.5 - (m * cw + (m - 1) * gap) / 2
    step_t = min(0.7, max(0.4, d * 0.35 / m))
    for i, cd in enumerate(cards):
        tk = t + 0.8 + i * step_t
        cx = x0 + i * (cw + gap)
        col = COLORS.get(cd.get("color", "blue"), BLUE)
        rect(tk, t + d, cx, 0.31, cw, 0.43, WHITE, radius=18, stroke=LINE, anim="up", role="card")
        y = 0.365
        if cd.get("label"):
            pill(tk + 0.1, t + d, cd["label"], cx + 0.022, y, 18, col, pad=0.03)
            y += 0.075
        if cd.get("big"):
            bsize = 50
            while bsize > 30 and width(cd["big"], bsize, True) > cw - 0.044:
                bsize -= 2
            text(tk + 0.2, t + d, cd["big"], cx + 0.022, y + 0.02, bsize, col, bold=True, anim="left")
            y += 0.095
        if cd.get("title"):
            y = lines_block(tk + 0.25, t + d, cd["title"], cx + 0.022, y + 0.005, 25 if m >= 4 else 27, cw - 0.044, NAVY, bold=True, anim="left") + 0.014
        if cd.get("desc"):
            lines_block(tk + 0.35, t + d, cd["desc"], cx + 0.022, y + 0.004, 19 if m >= 4 else 20, cw - 0.044, GRAY, gap=1.42, anim="fade")
    subtitles(t, t + d, sec)
    stage(t, t + d, 0.0)
    return t + d


def sec_list(t, sec):
    """제목 아래에 번호가 붙은 항목을 세로로 늘어놓는다(문제점, 기대 효과, 향후 계획 등)."""
    items = sec["items"]
    d = auto_dur(sec, 4.5 + 1.3 * len(items))
    col = COLORS.get(sec.get("color", "blue"), BLUE)
    header(t, t + d)
    rect(t, t + d, 0.05, 0.13, 0.9, 0.66, PANEL, radius=22, role="panel", anim="fade")
    text(t + 0.2, t + d, sec["headline"], 0.5, 0.205, 35, NAVY, bold=True, align="c", anim="up")
    n = len(items)
    row = min(0.118, 0.47 / n)
    y = 0.275 + row / 2 + (0.47 - row * n) / 2
    step_t = min(0.9, max(0.45, d * 0.45 / n))
    for i, it in enumerate(items):
        ti = t + 0.8 + i * step_t
        if isinstance(it, str):
            it = dict(title=it)
        cw_ = 0.034
        rect(ti, t + d, 0.1, y - cw_ * ASPECT / 2, cw_, cw_ * ASPECT, col, radius=40, anim="pop")
        text(ti + 0.08, t + d, str(i + 1), 0.1 + cw_ / 2, y + 0.002, 21, WHITE, bold=True, align="c", anim="fade")
        if it.get("desc"):
            text(ti + 0.15, t + d, it["title"], 0.155, y - 0.021, 25, NAVY, bold=True, anim="left")
            text(ti + 0.25, t + d, it["desc"], 0.155, y + 0.026, 19, GRAY, anim="fade")
        else:
            text(ti + 0.15, t + d, it["title"], 0.155, y + 0.002, 26, NAVY, bold=True, anim="left")
        if i < n - 1:
            rect(ti, t + d, 0.1, y + row / 2 - 0.0015, 0.8, 0.003, LINE, anim="fade")
        y += row
    subtitles(t, t + d, sec)
    stage(t, t + d, 0.0)
    return t + d


def sec_compare(t, sec):
    """도입 전과 후를 항목별로 나란히 견준다."""
    rows = sec["rows"]
    d = auto_dur(sec, 5.0 + 1.3 * len(rows))
    header(t, t + d)
    rect(t, t + d, 0.05, 0.13, 0.9, 0.66, PANEL, radius=22, role="panel", anim="fade")
    text(t + 0.2, t + d, sec["headline"], 0.5, 0.2, 35, NAVY, bold=True, align="c", anim="up")
    xb, xa = 0.47, 0.78
    pill(t + 0.5, t + d, sec.get("before_label", "도입 전"), xb, 0.288, 20, NAVY, center=True)
    pill(t + 0.6, t + d, sec.get("after_label", "도입 후"), xa, 0.288, 20, BLUE, center=True)
    n = len(rows)
    row = min(0.1, 0.42 / n)
    y = 0.335 + row / 2 + (0.42 - row * n) / 2
    step_t = min(0.9, max(0.45, d * 0.45 / n))
    for i, r in enumerate(rows):
        ti = t + 1.0 + i * step_t
        text(ti, t + d, r["label"], 0.09, y, 23, NAVY, bold=True, anim="left")
        bl = wrap(r["before"], 21, 0.25)
        for k, ln in enumerate(bl):
            text(ti + 0.15, t + d, ln, xb, y + (k - (len(bl) - 1) / 2) * 0.038, 21, GRAY, align="c", anim="fade")
        add("bar", ti + 0.35, t + d, x=0.612, y=y - 0.003, w=0.03, h=0.006, color=ORANGE, in_dur=0.35)
        al = wrap(r["after"], 22, 0.26, True)
        for k, ln in enumerate(al):
            text(ti + 0.55, t + d, ln, xa, y + (k - (len(al) - 1) / 2) * 0.04, 22, BLUE, bold=True, align="c", anim="fade")
        if i < n - 1:
            rect(ti, t + d, 0.085, y + row / 2 - 0.0015, 0.83, 0.003, LINE, anim="fade")
        y += row
    subtitles(t, t + d, sec)
    stage(t, t + d, 0.0)
    return t + d


def sec_tour(t, sec):
    """3D 라인 모형을 공정 순서대로 따라가며 설명한다. 단계마다 카메라가 그 설비로 다가간다."""
    steps = sec["steps"]
    n = len(steps)
    t_start = t
    center = [0.69, 0.46]
    px, pw = 0.035, 0.37  # 설명 판(왼쪽 아래)
    over = float(sec.get("overview_dur", 5.0))
    step_durs = [auto_dur(dict(caption=s.get("caption", ""), **({"dur": s["dur"]} if "dur" in s else {})), 7.5) for s in steps]
    t_end = t + over + sum(step_durs)
    header(t, t_end)
    hw = width(sec["headline"], 27, True) + 0.04
    rect(t, t_end, 0.035, 0.125, hw, 0.07, PANEL, radius=16, role="panel", anim="fade")
    text(t + 0.2, t_end, sec["headline"], 0.055, 0.162, 27, NAVY, bold=True, anim="left")
    # 처음: 전체 라인을 한눈에. 공정 번호표가 설비 위에 뜬다.
    if over > 0:
        p_over = pose("overview", center=[0.5, 0.45], radius=22.0)
        stage(t, t + over, 1.0, pose("overview", center=[0.5, 0.45], radius=25.0, az=-0.5), p_over)
        for i, s in enumerate(steps):
            st = STATIONS[s["focus"]]
            MARKERS.append(dict(t0=round(t + 0.8 + i * 0.35, 3), t1=round(t + over, 3), anchor=st["anchor"], text=f"{i + 1:02d}", color=ORANGE if i == n - 1 else BLUE))
        if sec.get("overview_caption"):
            subtitles(t, t + over, dict(caption=sec["overview_caption"]))
        t += over
    prev = pose("overview", center=center)
    for i, s in enumerate(steps):
        d = step_durs[i]
        st = STATIONS[s["focus"]]
        col = ORANGE if i == n - 1 else BLUE
        # 설명 판의 높이는 글의 양에 맞추고, 아래쪽 끝은 늘 같은 자리에 둔다.
        rows_t = len(wrap(s["title"], 31, pw - 0.044, True))
        rows_d = len(wrap(s["desc"], 21, pw - 0.044)) if s.get("desc") else 0
        rows_p = len(wrap(s["point"], 19, pw - 0.062, True)) if s.get("point") else 0
        ph = 0.128 + rows_t * 31 * 1.32 / 720 + 0.012 + (rows_d * 21 * 1.4 / 720 + 0.016 if rows_d else 0) + (rows_p * 19 * 1.32 / 720 + 0.012 if rows_p else 0) + 0.004
        py = 0.80 - ph
        rect(t, t + d, px, py, pw, ph, PANEL, radius=18, role="panel", anim="fade")
        w1 = pill(t + 0.15, t + d, f"공정 {i + 1:02d}", px + 0.022, py + 0.052, 19, col, pad=0.032)
        text(t + 0.25, t + d, f"{i + 1} / {n}", px + 0.022 + w1 + 0.014, py + 0.054, 17, GRAY, anim="fade")
        y = lines_block(t + 0.35, t + d, s["title"], px + 0.022, py + 0.128, 31, pw - 0.044, NAVY, bold=True, anim="left") + 0.012
        if s.get("desc"):
            y = lines_block(t + 0.55, t + d, s["desc"], px + 0.022, y + 0.004, 21, pw - 0.044, INK, gap=1.4, anim="fade") + 0.012
        if s.get("point"):
            rect(t + 0.9, t + d, px + 0.022, y + 0.002, 0.009, 0.016, ORANGE, anim="pop")
            lines_block(t + 0.95, t + d, s["point"], px + 0.04, y + 0.01, 19, pw - 0.062, col, bold=True, anim="left")
        # 진행 표시(오른쪽 위 점). 배경 위에서도 보이게 작은 판을 깐다.
        rect(t, t + d, 0.96 - n * 0.02 - 0.012, 0.122, n * 0.02 + 0.014, 0.046, PANEL, radius=14, role="panel", anim="fade", in_dur=0.2, out_dur=0.1)
        for k in range(n):
            dw = 0.011
            rect(t, t + d, 0.96 - (n - k) * 0.02, 0.135, dw, dw * ASPECT, ORANGE if k == i else LINE, radius=20, anim="fade", in_dur=0.2, out_dur=0.1)
        here = pose(s["focus"], center=center)
        there = pose(s["focus"], center=center, az=st["az"] + (0.14 if i % 2 == 0 else -0.14))
        move = min(1.6, d * 0.3)
        SHOW3D.append(dict(t0=round(t, 3), t1=round(t + d, 3), alpha=1.0, top=0.106))
        CAM_KEYS.append(dict(t=round(t, 3), **prev))
        CAM_KEYS.append(dict(t=round(t + move, 3), **here))
        CAM_KEYS.append(dict(t=round(t + d, 3), **there))
        CALLOUTS.append(dict(t0=round(t + move * 0.7, 3), t1=round(t + d, 3), x=px + pw, y=py + 0.052, anchor=st["anchor"], color=col))
        subtitles(t, t + d, dict(caption=s.get("caption", "")))
        prev = there
        t += d
    return t


def sec_kpi(t, sec):
    d = auto_dur(sec, 8.0)
    header(t, t + d)
    rect(t, t + d, 0.05, 0.13, 0.9, 0.66, PANEL, radius=22, role="panel", anim="fade")
    text(t + 0.2, t + d, sec["headline"], 0.5, 0.205, 36, NAVY, bold=True, align="c", anim="up")
    m = len(sec["items"])
    cw, gap = (0.26, 0.03) if m <= 3 else (0.2, 0.02)
    x0 = 0.5 - (m * cw + (m - 1) * gap) / 2
    for i, it in enumerate(sec["items"]):
        tk = t + 0.7 + i * 0.5
        cx = x0 + i * (cw + gap)
        col = ORANGE if it.get("accent") == "orange" else BLUE
        rect(tk, t + d, cx, 0.28, cw, 0.40, WHITE, radius=18, stroke=LINE, anim="up", role="card")
        text(tk + 0.1, t + d, it["label"], cx + cw / 2, 0.335, 24, NAVY, bold=True, align="c", anim="fade")
        add("counter", tk + 0.2, t + d, x=cx + cw / 2, y=0.455, size=70 if m <= 3 else 56, color=col, weight="b", align="c",
            to=it["value"], decimals=it.get("decimals", 0), prefix=it.get("prefix", ""), suffix=it.get("suffix", "%"), count_dur=1.6, anim="fade", **{"from": 0})
        rect(tk + 0.2, t + d, cx + 0.03, 0.548, cw - 0.06, 0.012, LINE, radius=4, anim="fade")
        add("bar", tk + 0.3, t + d, x=cx + 0.03, y=0.548, w=(cw - 0.06) * min(1.0, abs(it["value"]) / 100), h=0.012, color=col, in_dur=1.5)
        text(tk + 0.5, t + d, it.get("detail", ""), cx + cw / 2, 0.615, 19, GRAY, align="c", anim="fade")
    if sec.get("footnote"):
        text(t + 2.4, t + d, sec["footnote"], 0.5, 0.735, 16, GRAY, align="c", anim="fade")
    subtitles(t, t + d, sec)
    stage(t, t + d, 0.0)
    return t + d


def sec_closing(t, sec):
    d = auto_dur(sec, 5.5)
    rect(t, t + d, 0.14, 0.27, 0.72, 0.50, PANEL, radius=22, role="panel", anim="fade")
    y = lines_block(t + 0.3, t + d, sec["line"], 0.5, 0.385, 41, 0.64, NAVY, bold=True, align="c", anim="up")
    add("bar", t + 0.8, t + d, x=0.44, y=y - 0.012, w=0.12, h=0.007, color=ORANGE, in_dur=0.6)
    text(t + 1.0, t + d, C["company"], 0.5, y + 0.055, 31, BLUE, bold=True, align="c", anim="fade")
    for i, cr in enumerate(sec.get("credits", [])):
        text(t + 1.4 + i * 0.3, t + d, cr, 0.5, y + 0.135 + i * 0.047, 19, GRAY, align="c", anim="fade")
    subtitles(t, t + d, sec)
    stage(t, t + d, 0.55, *drift_pose(radius=22.0), top=0.0)
    return t + d


BUILDERS = dict(intro=sec_intro, footage=sec_footage, flow=sec_flow, cards=sec_cards, list=sec_list, compare=sec_compare, tour=sec_tour, kpi=sec_kpi, closing=sec_closing)

if "sections" in C:
    LAYOUT = C["sections"]
else:  # 짧은 틀: 예전 내용 파일을 그대로 쓴다
    LAYOUT = [dict(type="intro", name="intro"), dict(type="footage", name="before", tag="도입 전", color="navy", **C["before"]), dict(type="flow", name="flow", **{"dur": 5.5, **C["flow"]}),
              dict(type="footage", name="after", tag="도입 후", color="blue", **C["after"]), dict(type="kpi", name="kpi", **{"dur": 8.0, **C["kpi"]}), dict(type="closing", name="closing", **{"dur": 5.5, **C["closing"]})]

t = 0.0
side_show = {}
for i, sec in enumerate(LAYOUT):
    kind = sec["type"]
    if kind not in BUILDERS:
        sys.exit(f"알 수 없는 구간 종류: {kind} (쓸 수 있는 종류: {' · '.join(BUILDERS)})")
    name = sec.get("name") or f"{kind}{i + 1}"
    t0 = t
    t = BUILDERS[kind](t, sec)
    sections.append(dict(name=name, type=kind, t0=round(t0, 3), t1=round(t, 3)))
    if kind in ("intro", "closing"):
        side_show[name] = 0.55
    elif kind in ("flow", "tour"):
        side_show[name] = 1.0

# 3D 진하기 열쇠값: 이웃한 구간이 둘 다 3D를 보이면 사이에서 꺼지지 않게 잇는다.
ALPHA_KEYS = []
for i, s in enumerate(SHOW3D):
    prev_a = SHOW3D[i - 1]["alpha"] if i and abs(SHOW3D[i - 1]["t1"] - s["t0"]) < 1e-6 else 0.0
    next_a = SHOW3D[i + 1]["alpha"] if i + 1 < len(SHOW3D) and abs(SHOW3D[i + 1]["t0"] - s["t1"]) < 1e-6 else 0.0
    if s["alpha"] <= 0:
        continue
    fi, fo = min(0.5, (s["t1"] - s["t0"]) / 3), min(0.4, (s["t1"] - s["t0"]) / 3)
    ALPHA_KEYS += [[s["t0"], prev_a], [round(s["t0"] + fi, 3), s["alpha"]]]
    ALPHA_KEYS += [[s["t1"], s["alpha"]]] if next_a > 0 else [[round(s["t1"] - fo, 3), s["alpha"]], [s["t1"], 0.0]]
CAM_KEYS.sort(key=lambda k: k["t"])

spec = dict(
    version=2, duration=round(t, 3), aspect=ASPECT,
    colors=dict(navy=NAVY, blue=BLUE, orange=ORANGE, gray=GRAY, line=LINE, white=WHITE, ink=INK, bg="#F3F5F8", floor="#E4E8EE"),
    sections=sections, elements=E, clips=clips_out, window=WIN,
    side_view=dict(center_y=0.435, span=19.5, origin_x=-0.4, show=side_show),
    view3d=dict(mode=C.get("python_view", "3d"), alpha=ALPHA_KEYS, clip=[[s["t0"], s["t1"], s["top"]] for s in SHOW3D if s["alpha"] > 0 and s["top"] > 0], camera=CAM_KEYS, callouts=CALLOUTS, markers=MARKERS, floor=FLOOR, fov=30),
    line3d=dict(parts=parts, groups=groups, props=PROPS, look=LOOK3D, camera=dict(target=[-0.4, 1.0, 0], radius=19.0, height=7.4, fov=30, sweep=[-0.55, 0.55])),
    narration=sorted(NARRATION, key=lambda n: n["t0"]),
    missing_glyphs=check_glyphs(),
    # 엔진마다 글자 크기 단위가 달라, 기준 문구의 폭(글자 크기 1에 대한 비율)을 함께 넘겨 맞추게 한다.
    font_ref=dict(text="가나다라ABC123", r=font(1000).getlength("가나다라ABC123") / 1000, b=font(1000, True).getlength("가나다라ABC123") / 1000),
)
out_text = json.dumps(spec, ensure_ascii=False, separators=(",", ":"))
for o in a.out:
    Path(o).parent.mkdir(parents=True, exist_ok=True)
    Path(o).write_text(out_text, encoding="utf8")
print(json.dumps(dict(duration=spec["duration"], elements=len(E), clips=len(clips_out), missing=spec["missing_glyphs"],
                      sections=[[s["name"], round(s["t1"] - s["t0"], 1)] for s in sections]), ensure_ascii=False))
