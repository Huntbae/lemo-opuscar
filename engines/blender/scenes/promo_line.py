"""홍보영상 공정 라인의 실사풍 배경판 — 설계도(promo.spec.json)의 라인 모형을 공장 바닥·조명·금속 재질로 렌더한다.

Python 손그림 판이 3D 모형을 보여 주는 구간(공정 흐름, 공정 따라가기 등)의 배경으로 쓰인다.
카메라는 설계도의 view3d.camera 열쇠 장면을 Python 판과 똑같이 따라가므로, 그 위에 얹는 안내선과 번호표가 설비에 정확히 맞는다.
글자와 판은 여기서 그리지 않는다. 3D가 보이는 프레임만 plate_00000.jpg(0부터 센 프레임 번호)로 저장한다.

    cv promo 내용.json --only python --real3d          (배경판 렌더 → Python 판에 깔기까지 한 번에)

환경 변수: CV_PLATE_STILLS="12.5,80" 이면 그 시각(초)의 장면만 시험 렌더. CV_PLATE_EXPOSURE 로 밝기 조절.
설계도 line3d.props 에 적힌 설비(로봇·지그·울타리·제어반)는 단순 도형 대신 구체적인 모형으로 세운다(CV_PLATE_DETAIL=0 이면 끈다).
설계도 좌표 (x, y, z)는 Blender 좌표 (x, -z, y)로 옮긴다.
"""
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cvblender as cv  # noqa: E402

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

ctx = cv.begin()
spec_path = os.environ.get("CV_PROMO_SPEC") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "promo.spec.json")
with open(spec_path, encoding="utf8") as fh:
    S = json.load(fh)
L3, V3 = S["line3d"], S["view3d"]
LK = L3.get("look", {})  # 현장 분위기(바닥·도장 색)
scene = ctx.scene
ENGINE = ctx.engine if ctx.engine != "auto" else ("eevee" if cv._has_gpu_for_eevee() else "cycles")
CYC = ENGINE == "cycles"  # 경로 추적(Cycles): 빛이 벽과 바닥에 되비치는 것까지 계산해 가장 사실적이다


def B(p):
    return (p[0], -p[2], p[1])


def lerp(a, b, u):
    return a + (b - a) * u


# --------------------------------------------------------------------------- 재질
def pbr(name, color, metallic=0.0, roughness=0.5, emission=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = cv.srgb(color)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if coat and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
    if emission:
        bsdf.inputs["Emission Color"].default_value = cv.srgb(color)
        bsdf.inputs["Emission Strength"].default_value = emission
    return m


# 설계도의 색 → 실제 재질(금속성, 거칠기, 코팅)
LOOK = {
    "#C9CED6": (1.0, 0.34, 0.0),  # 알루미늄 프로파일·스테인리스
    "#B5BBC6": (1.0, 0.22, 0.0),  # 실린더 로드
    "#2F3238": (0.55, 0.42, 0.0),  # 검은 아노다이징(카메라, 조명 갓, 부품)
    "#3A3F47": (0.0, 0.88, 0.0),  # 고무 벨트
    "#2F6FD6": (0.0, 0.42, 0.2),  # 플라스틱 상자
    "#EFEBDD": (0.0, 0.48, 0.3),  # 크림색 도장
    "#3FA672": (0.0, 0.38, 0.4),  # 초록 도장(피더 통)
    "#D9534F": (0.0, 0.45, 0.2),  # 빨간 통
    "#F2C230": (0.0, 0.45, 0.3),  # 노란 안전색
    "#3B3F45": (0.0, 0.7, 0.0),  # 팔레트
    "#DDE2EA": (0.0, 0.5, 0.3),  # 제어반 도장
    "#F4F3EF": (0.0, 0.28, 0.6),  # 로봇 팔(광택 도장)
    "#ED7D31": (0.0, 0.4, 0.3),  # 로봇 관절 덮개
    "#E8642C": (0.0, 0.36, 0.5),  # 산업용 로봇 도장(주황)
    "#D5D9DE": (1.0, 0.36, 0.0),  # 아연도금 강판(차체 판)
    "#B87333": (1.0, 0.3, 0.0),  # 구리 전극
    "#5B6470": (0.7, 0.5, 0.0),  # 지그 받침(도장한 강재)
}
_mats = {}


def mat(color, emit=0.0):
    key = (color.upper(), emit)
    if key not in _mats:
        me, ro, co = LOOK.get(next((k for k in LOOK if k.upper() == color.upper()), ""), (0.0, 0.5, 0.0))
        _mats[key] = pbr(f"m{len(_mats)}", color, me, ro, emission=emit * 6.0 if emit else 0.0, coat=co)
    return _mats[key]


def smooth(obj, angle=0.7):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.object.shade_auto_smooth(angle=angle)
    except Exception:  # noqa: BLE001
        for p in obj.data.polygons:
            p.use_smooth = True


def add_box(loc, size, material, yaw=0.0, parent=None, bevel=None):
    """모서리를 살짝 굴린 상자. size는 설계도 기준 (가로 x, 높이 y, 깊이 z)."""
    sx, sy, sz = size
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.active_object
    obj.scale = (sx, sz, sy)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.rotation_euler = (0, 0, yaw)
    w = bevel if bevel is not None else min(0.02, min(sx, sy, sz) * 0.2)
    if w > 0.0015:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = w
        mod.segments = 3
        smooth(obj)
    obj.data.materials.append(material)
    if parent is not None:
        obj.parent = parent
    return obj


def add_cyl(loc, r, h, material, axis="y", parent=None):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, vertices=56, location=loc)
    obj = bpy.context.active_object
    if axis == "x":
        obj.rotation_euler = (0, math.pi / 2, 0)
    elif axis == "z":
        obj.rotation_euler = (math.pi / 2, 0, 0)
    w = min(0.015, min(r, h) * 0.2)
    if w > 0.0015:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = w
        mod.segments = 3
        mod.limit_method = "ANGLE"
    smooth(obj)
    obj.data.materials.append(material)
    if parent is not None:
        obj.parent = parent
    return obj


def add_sphere(loc, r, material, squash=1.0, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=48, ring_count=24)
    obj = bpy.context.active_object
    obj.scale = (1, 1, squash)
    for p in obj.data.polygons:
        p.use_smooth = True
    obj.data.materials.append(material)
    if parent is not None:
        obj.parent = parent
    return obj


# --------------------------------------------------------------------------- Blender 축으로 바로 쌓는 도우미(잔손질용)
_CUBE_F = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def boxes_mesh(name, items, material, parent=None):
    """상자 여러 개를 한 덩어리 메시로 만든다(물체 수를 줄여 장면을 빨리 짓는다). items: (자리, 크기, y축 기울기) 목록."""
    verts, faces = [], []
    for loc, size, tilt in items:
        n0 = len(verts)
        ct, st = math.cos(tilt), math.sin(tilt)
        for x in (-1, 1):
            for y in (-1, 1):
                for z in (-1, 1):
                    vx, vy, vz = x * size[0] / 2, y * size[1] / 2, z * size[2] / 2
                    verts.append((loc[0] + vx * ct + vz * st, loc[1] + vy, loc[2] - vx * st + vz * ct))
        faces += [tuple(n0 + i for i in f) for f in _CUBE_F]
    obj = cv.mesh_object(name, verts, faces, material, smooth=False)
    if parent is not None:
        obj.parent = parent
    return obj


def bx(loc, size, material, parent=None, bevel=None, rot=None):
    """Blender 축 (x, y, z) 크기의 상자."""
    if bevel == 0:  # 모서리를 다듬지 않는 상자는 연산자 없이 바로 만든다(훨씬 빠르다)
        obj = boxes_mesh("bx", [((0, 0, 0), size, 0.0)], material, parent)
        obj.location = loc
        if rot:
            obj.rotation_euler = rot
        return obj
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.active_object
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if rot:
        obj.rotation_euler = rot
    w = bevel if bevel is not None else min(0.012, min(size) * 0.2)
    if w > 0.0015:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = w
        mod.segments = 3
        smooth(obj)
    obj.data.materials.append(material)
    if parent is not None:
        obj.parent = parent
    return obj


def cy(loc, r, depth, material, axis="Z", parent=None, verts=40, rot=None):
    """Blender 축 기준 원기둥. axis: 길이 방향."""
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, vertices=verts, location=loc)
    obj = bpy.context.active_object
    obj.rotation_euler = rot if rot else ((0, math.pi / 2, 0) if axis == "X" else (math.pi / 2, 0, 0) if axis == "Y" else (0, 0, 0))
    w = min(0.01, min(r, depth) * 0.2)
    if w > 0.0015:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = w
        mod.segments = 2
        mod.limit_method = "ANGLE"
    smooth(obj)
    obj.data.materials.append(material)
    if parent is not None:
        obj.parent = parent
    return obj


def child(name, loc, parent):
    e = cv.empty(name, loc)
    e.parent = parent
    return e


def node_of(m, kind):
    return next(n for n in m.node_tree.nodes if n.type == kind)


def set_blend(m):
    """구멍 뚫린 재질(철망·투명판)이 EEVEE에서 비쳐 보이게 한다."""
    for attr, val in (("surface_render_method", "DITHERED"), ("blend_method", "HASHED"), ("shadow_method", "HASHED")):
        if hasattr(m, attr):
            try:
                setattr(m, attr, val)
            except Exception:  # noqa: BLE001
                pass


DETAIL = os.environ.get("CV_PLATE_DETAIL", "1") != "0"  # 0이면 예전처럼 단순 도형만

# --------------------------------------------------------------------------- 공장 환경: 바닥, 안전선, 벽, 지붕, 조명, 뒤쪽 선반
cv.sky_world(ctx, "#eef2f6", "#cfd6dd", strength=float(os.environ.get("CV_PLATE_WORLD", 0.12 if CYC else 0.22)))
# 높은 창에서 드는 빛(Python 판의 빛 방향과 같게 왼쪽 앞 위에서)
cv.sun_light((-5.0, -6.5, 12.0), energy=float(os.environ.get("CV_PLATE_SUN", 2.2)), color="#fff1dc", angle_deg=4.0)

FL = V3["floor"]
x0, x1, z0, z1 = FL["x0"], FL["x1"], FL["z0"], FL["z1"]
HALL_X = 36.0  # 건물 반폭
ROOF = 8.4   # 트러스 높이
WALL_H = 13.0  # 뒷벽 높이(높은 카메라에서도 벽 위가 보이지 않게)

# 바닥: 초록 에폭시. 얼룩(닳은 자리)과 거칠기 차이, 잔 요철을 준다.
floor_mat = pbr("Floor", "#3A7A5C", 0.0, 0.3, coat=0.2 if LK.get("floor") else 0.45)
nt = floor_mat.node_tree
bsdf = node_of(floor_mat, "BSDF_PRINCIPLED")
if "Coat Roughness" in bsdf.inputs:
    bsdf.inputs["Coat Roughness"].default_value = 0.28  # 천장 조명이 바닥에 또렷한 원으로 비치지 않게
big = nt.nodes.new("ShaderNodeTexNoise")
big.inputs["Scale"].default_value = 0.35
big.inputs["Detail"].default_value = 8.0
fine = nt.nodes.new("ShaderNodeTexNoise")
fine.inputs["Scale"].default_value = 9.0
fine.inputs["Detail"].default_value = 5.0
rough = nt.nodes.new("ShaderNodeMapRange")
rough.inputs["To Min"].default_value = LK.get("floor_rough", [0.2, 0.46])[0]
rough.inputs["To Max"].default_value = LK.get("floor_rough", [0.2, 0.46])[1]
nt.links.new(big.outputs["Fac"], rough.inputs["Value"])
nt.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
tone = nt.nodes.new("ShaderNodeMix")
tone.data_type = "RGBA"
tone.inputs["A"].default_value = cv.srgb(LK.get("floor", ["#2F6A4F", "#46886A"])[0])
tone.inputs["B"].default_value = cv.srgb(LK.get("floor", ["#2F6A4F", "#46886A"])[1])
nt.links.new(big.outputs["Fac"], tone.inputs["Factor"])
if LK.get("floor"):  # 오래 쓴 바닥: 바퀴 자국과 먼지 얼룩
    dirt = nt.nodes.new("ShaderNodeTexNoise")
    dirt.inputs["Scale"].default_value = 1.7
    dirt.inputs["Detail"].default_value = 10.0
    dirt.inputs["Roughness"].default_value = 0.7
    dmap = nt.nodes.new("ShaderNodeMapRange")
    dmap.inputs["From Min"].default_value = 0.38
    dmap.inputs["From Max"].default_value = 0.72
    dmap.inputs["To Min"].default_value = 1.0
    dmap.inputs["To Max"].default_value = 0.62
    dmul = nt.nodes.new("ShaderNodeMix")
    dmul.data_type = "RGBA"
    dmul.blend_type = "MULTIPLY"
    dmul.inputs["Factor"].default_value = 1.0
    nt.links.new(dirt.outputs["Fac"], dmap.inputs["Value"])
    nt.links.new(tone.outputs["Result"], dmul.inputs["A"])
    nt.links.new(dmap.outputs["Result"], dmul.inputs["B"])
    nt.links.new(dmul.outputs["Result"], bsdf.inputs["Base Color"])
else:
    nt.links.new(tone.outputs["Result"], bsdf.inputs["Base Color"])
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.06
bump.inputs["Distance"].default_value = 0.01
nt.links.new(fine.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0))
bpy.context.active_object.scale = (HALL_X * 2 + 20, 60, 1)
bpy.context.active_object.data.materials.append(floor_mat)

line_mat = pbr("SafetyLine", "#E9B820", 0.0, 0.5)
for (cx, cz, w, d) in (((x0 + x1) / 2, z1, x1 - x0, 0.1), ((x0 + x1) / 2, z0, x1 - x0, 0.1), (x0, (z0 + z1) / 2, 0.1, z1 - z0), (x1, (z0 + z1) / 2, 0.1, z1 - z0)):
    add_box(B([cx, 0.002, cz]), [w, 0.004, d], line_mat, bevel=0)
walk_mat = pbr("Walkway", "#A9B4BC", 0.0, 0.62)  # 라인 앞 통로
add_box(B([0, 0.0015, z1 + 1.7]), [HALL_X * 2, 0.003, 2.2], walk_mat, bevel=0)
for wz in (z1 + 0.55, z1 + 2.85):
    add_box(B([0, 0.0025, wz]), [HALL_X * 2, 0.004, 0.1], line_mat, bevel=0)
# 양 끝 작업 구역의 빗금(노랑·검정)
hz = pbr("Hazard", "#E9B820", 0.0, 0.5)
hnt = hz.node_tree
hb = node_of(hz, "BSDF_PRINCIPLED")
tc = hnt.nodes.new("ShaderNodeTexCoord")
wave = hnt.nodes.new("ShaderNodeTexWave")
wave.inputs["Scale"].default_value = 3.2
wave.bands_direction = "DIAGONAL"
step = hnt.nodes.new("ShaderNodeMath")
step.operation = "GREATER_THAN"
step.inputs[1].default_value = 0.5
hm = hnt.nodes.new("ShaderNodeMix")
hm.data_type = "RGBA"
hm.inputs["A"].default_value = cv.srgb("#1B1D20")
hm.inputs["B"].default_value = cv.srgb("#E9B820")
hnt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
hnt.links.new(wave.outputs["Fac"], step.inputs[0])
hnt.links.new(step.outputs[0], hm.inputs["Factor"])
hnt.links.new(hm.outputs["Result"], hb.inputs["Base Color"])
for hx in (x0 + 0.9, x1 - 0.9):
    add_box(B([hx, 0.003, z1 - 0.5]), [1.5, 0.004, 0.22], hz, bevel=0)

# 벽(샌드위치 패널), 허리띠, H기둥, 높은 창
wall_mat = pbr("Wall", "#CDD3D8", 0.0, 0.62)
wnt = wall_mat.node_tree
wtc = wnt.nodes.new("ShaderNodeTexCoord")
wmap = wnt.nodes.new("ShaderNodeMapping")
wmap.inputs["Scale"].default_value = (5.0, 0.0, 0.0)
wwave = wnt.nodes.new("ShaderNodeTexWave")
wwave.inputs["Scale"].default_value = 1.0
wbump = wnt.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.35
wnt.links.new(wtc.outputs["Object"], wmap.inputs["Vector"])
wnt.links.new(wmap.outputs["Vector"], wwave.inputs["Vector"])
wnt.links.new(wwave.outputs["Fac"], wbump.inputs["Height"])
wnt.links.new(wbump.outputs["Normal"], node_of(wall_mat, "BSDF_PRINCIPLED").inputs["Normal"])
dado_mat = pbr("Dado", "#7F93A8", 0.0, 0.6)
col_mat = pbr("Column", "#9AA5AF", 0.2, 0.5)
truss_mat = pbr("Truss", "#59626B", 0.5, 0.55)
WALL_Z = -9.0
add_box(B([0, WALL_H / 2, WALL_Z]), [HALL_X * 2 + 20, WALL_H, 0.3], wall_mat, bevel=0)
add_box(B([0, 0.6, WALL_Z + 0.17]), [HALL_X * 2 + 20, 1.2, 0.05], dado_mat, bevel=0)
win_mat = pbr("Window", "#EAF4FF", 0.0, 0.2, emission=float(os.environ.get("CV_PLATE_WINDOW", 2.4)))
for cx in range(-40, 41, 8):
    add_box(B([cx + 3.0, WALL_H / 2, WALL_Z + 0.32]), [0.36, WALL_H, 0.4], col_mat)
    add_box(B([cx + 3.0, WALL_H / 2, WALL_Z + 0.32]), [0.5, WALL_H, 0.05], col_mat)
    bpy.ops.mesh.primitive_plane_add(size=1, location=B([cx - 1.0, 6.2, WALL_Z + 0.16]), rotation=(math.pi / 2, 0, 0))
    win = bpy.context.active_object
    win.scale = (4.6, 1.7, 1)
    win.data.materials.append(win_mat)
    add_box(B([cx - 1.0, 6.2, WALL_Z + 0.17]), [0.06, 1.7, 0.03], col_mat, bevel=0)
    add_box(B([cx - 1.0, 6.2, WALL_Z + 0.17]), [4.6, 0.06, 0.03], col_mat, bevel=0)
# 트러스와 천장 조명(하이베이). 카메라와 라인 사이를 가리지 않도록 라인 위와 뒤쪽에만 건다.
def no_shadow(obj):
    """그림자도, 바닥에 비친 상도 만들지 않는 천장 구조물."""
    for attr in ("visible_shadow", "visible_glossy"):
        if hasattr(obj, attr):
            setattr(obj, attr, False)
    return obj


TZ0, TZ1 = WALL_Z + 0.4, 2.2
for tx in range(-36, 37, 6):
    no_shadow(add_box(B([tx, ROOF - 0.2, (TZ0 + TZ1) / 2]), [0.16, 0.4, TZ1 - TZ0], truss_mat, bevel=0))
lamp_mat = pbr("HighBay", "#FFF6E6", 0.0, 0.3, emission=float(os.environ.get("CV_PLATE_LAMP", 14.0)))
shade_mat = pbr("HighBayShade", "#3A3F45", 0.6, 0.4)
LAMP_W = float(os.environ.get("CV_PLATE_AREA", 900))
for lx in (-15.0, -9.0, -3.0, 3.0, 9.0, 15.0):
    for lz in (-5.0, -1.0, 4.5):
        if lz < TZ1:  # 앞줄 조명은 빛만 내고 기구는 달지 않는다(카메라 앞을 가리므로)
            no_shadow(cy((lx, -lz, ROOF - 1.02), 0.3, 0.05, lamp_mat))
            no_shadow(cy((lx, -lz, ROOF - 0.9), 0.34, 0.22, shade_mat))
            no_shadow(cy((lx, -lz, ROOF - 0.5), 0.015, 0.6, shade_mat))
        light = bpy.data.lights.new("HighBay", "SPOT")
        light.energy = LAMP_W
        light.spot_size = math.radians(150)
        light.spot_blend = 0.6
        light.shadow_soft_size = 0.35
        light.color = (1.0, 0.97, 0.92)
        light.specular_factor = 0.25  # 바닥에 동그란 흰 점으로 찍히지 않게
        light.use_shadow = CYC or (abs(lz + 1.0) < 0.1 and abs(lx) < 13)  # EEVEE에서는 그림자를 라인 바로 위 줄만(그림자 버퍼와 렌더 시간을 아낀다)
        for attr, val in (("use_shadow_jitter", True), ("shadow_jitter_overblur", 8.0)):
            if hasattr(light, attr):
                setattr(light, attr, val)
        lo = bpy.data.objects.new("HighBay", light)
        lo.location = (lx, -lz, ROOF - 1.1)
        scene.collection.objects.link(lo)

if DETAIL:
    # 뒤쪽 벽 앞의 적재 선반(파란 기둥 + 주황 보)과 상자, 케이블 트레이
    up_mat, beam_mat = pbr("RackUp", "#2B5FB0", 0.1, 0.45, coat=0.3), pbr("RackBeam", "#E0771E", 0.1, 0.45, coat=0.3)
    carton, wood = pbr("Carton", "#B08A5A", 0.0, 0.8), pbr("Wood", "#A8844F", 0.0, 0.85)
    crate_b = pbr("CrateBg", "#2F6FD6", 0.0, 0.45, coat=0.2)
    rz = WALL_Z + 1.4
    k = 0
    for rx in (-21.5, -17.0, -12.5, 12.5, 17.0, 21.5, 26.0, -26.0):
        for ux in (rx - 1.35, rx + 1.35):
            for uz in (rz - 0.5, rz + 0.5):
                bx((ux, -uz, 2.4), (0.09, 0.09, 4.8), up_mat)
        for lv in (0.15, 1.75, 3.35):
            for uz in (rz - 0.5, rz + 0.5):
                bx((rx, -uz, lv + 0.0), (2.7, 0.06, 0.12), beam_mat)
            for px_ in (rx - 0.68, rx + 0.68):
                k += 1
                bx((px_, -rz, lv + 0.13), (1.15, 1.0, 0.13), wood, bevel=0.01)
                if k % 3 == 0:
                    for cz_ in (0.36, 0.78):
                        bx((px_, -rz, lv + 0.2 + cz_ - 0.16), (1.0, 0.86, 0.38), crate_b, bevel=0.02)
                else:
                    hgt = 0.7 + 0.5 * ((k * 37) % 5) / 5
                    bx((px_, -rz, lv + 0.2 + hgt / 2), (1.02 - 0.08 * (k % 2), 0.9, hgt), carton, bevel=0.01)
    tray_mat = pbr("Tray", "#AEB6BE", 1.0, 0.4)
    cable_mat = pbr("Cable", "#17181A", 0.0, 0.6)
    ty_, tz_, tl_ = 3.6, WALL_Z + 0.5, HALL_X * 2
    bx((0, -tz_, ty_), (tl_, 0.34, 0.03), tray_mat, bevel=0)
    for sgn in (-1, 1):
        bx((0, -tz_ + sgn * 0.17, ty_ + 0.04), (tl_, 0.015, 0.09), tray_mat, bevel=0)
    for i_, off in enumerate((-0.09, 0.0, 0.08)):
        cy((0, -tz_ + off, ty_ + 0.045), 0.024 + 0.006 * (i_ % 2), tl_, cable_mat, axis="X", verts=12)
    for hx in range(-34, 35, 4):
        bx((hx, -tz_ + 0.02, ty_ - 0.05), (0.05, 0.4, 0.05), col_mat, bevel=0)
    # 통로 쪽 노란 보호 기둥
    for bx_ in [x0 - 0.6, x1 + 0.6]:
        cy((bx_, -(z1 + 0.2), 0.45), 0.07, 0.9, pbr(f"Bollard{bx_}", "#E9B820", 0.0, 0.45, coat=0.3))

# --------------------------------------------------------------------------- 잔손질 재질
def paint(name, color, rough=0.34, coat=0.5, metallic=0.0):
    """도장 면: 미세한 얼룩으로 거칠기를 흔들어 새것 같지 않게."""
    m = pbr(name, color, metallic, rough, coat=coat)
    t = m.node_tree
    n = t.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 14.0
    n.inputs["Detail"].default_value = 4.0
    r = t.nodes.new("ShaderNodeMapRange")
    r.inputs["To Min"].default_value = max(0.05, rough - 0.1)
    r.inputs["To Max"].default_value = min(1.0, rough + 0.14)
    co = t.nodes.new("ShaderNodeTexCoord")
    t.links.new(co.outputs["Object"], n.inputs["Vector"])
    t.links.new(n.outputs["Fac"], r.inputs["Value"])
    t.links.new(r.outputs["Result"], node_of(m, "BSDF_PRINCIPLED").inputs["Roughness"])
    if LK.get("worn"):  # 오래 쓴 설비: 큰 얼룩으로 색을 조금 죽인다
        g = t.nodes.new("ShaderNodeTexNoise")
        g.inputs["Scale"].default_value = 3.2
        g.inputs["Detail"].default_value = 9.0
        g.inputs["Roughness"].default_value = 0.65
        gm = t.nodes.new("ShaderNodeMapRange")
        gm.inputs["From Min"].default_value = 0.35
        gm.inputs["From Max"].default_value = 0.75
        gm.inputs["To Min"].default_value = 1.0
        gm.inputs["To Max"].default_value = 0.7
        mul = t.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        mul.inputs["A"].default_value = cv.srgb(color)
        t.links.new(co.outputs["Object"], g.inputs["Vector"])
        t.links.new(g.outputs["Fac"], gm.inputs["Value"])
        t.links.new(gm.outputs["Result"], mul.inputs["B"])
        t.links.new(mul.outputs["Result"], node_of(m, "BSDF_PRINCIPLED").inputs["Base Color"])
    return m


M_ORANGE = paint("RobotOrange", LK.get("robot", "#E05A1E"), 0.34 if LK.get("robot") else 0.3, 0.35 if LK.get("robot") else 0.6)
M_IVORY = paint("RobotIvory", "#E4E0D2", 0.36, 0.35)
M_CREAM = paint("RackCream", "#DDD8C6", 0.5, 0.15)
M_HOSE_Y = pbr("CableYellow", "#D8B21C", 0.0, 0.5)
M_HOSE_B = pbr("AirHoseBlue", "#2A62B8", 0.0, 0.45)
M_PRESS = paint("PressPart", "#C2C7CC", 0.42, 0.0, metallic=0.55)
M_DARK = paint("RobotDark", "#22252A", 0.45, 0.2, metallic=0.3)
M_STEEL = paint("ToolSteel", "#B9C0C8", 0.3, 0.0, metallic=1.0)
M_JIG = paint("JigSteel", "#5E6873", 0.42, 0.1, metallic=0.85)
M_PLATE = paint("JigPlate", "#8D96A0", 0.36, 0.0, metallic=1.0)
M_COPPER = pbr("Copper", "#C27A45", 1.0, 0.28)
M_RUBBER = pbr("Rubber", "#141516", 0.0, 0.7)
M_YELLOW = paint("SafetyYellow", "#E9B820", 0.4, 0.4)
M_BLUE = paint("TagBlue", "#2E66C9", 0.35, 0.5)
M_CAB = paint("CabinetGrey", "#D7DBDE", 0.45, 0.3)
M_SHEET = paint("Galvanized", "#C9CFD5", 0.3, 0.0, metallic=1.0)
M_SCREEN = pbr("Screen", "#5FAEFF", 0.0, 0.2, emission=5.0)
M_ALU = paint("Aluminium", "#C9CED6", 0.3, 0.0, metallic=1.0)
M_COBOT = paint("CobotBody", "#E6E8EA", 0.28, 0.6)
M_GREENP = paint("HammerGreen", "#3F8F6A", 0.42, 0.3)
M_PLASTIC = paint("CrateBlue", "#2F6FD6", 0.42, 0.2)
M_PALLET = paint("PalletGrey", "#3B3F45", 0.62, 0.0)
M_BELT = pbr("BeltRubber", "#26292E", 0.0, 0.72)
_bt = M_BELT.node_tree
_bn = _bt.nodes.new("ShaderNodeTexNoise")
_bn.inputs["Scale"].default_value = 60.0
_bb = _bt.nodes.new("ShaderNodeBump")
_bb.inputs["Strength"].default_value = 0.25
_bt.links.new(_bn.outputs["Fac"], _bb.inputs["Height"])
_bt.links.new(_bb.outputs["Normal"], node_of(M_BELT, "BSDF_PRINCIPLED").inputs["Normal"])
M_PARTS = pbr("PartsPile", "#33373D", 0.7, 0.45)  # 통 안에 쌓인 부품
_pt = M_PARTS.node_tree
_pn = _pt.nodes.new("ShaderNodeTexVoronoi")
_pn.inputs["Scale"].default_value = 26.0
_pb = _pt.nodes.new("ShaderNodeBump")
_pb.inputs["Strength"].default_value = 1.0
_pb.inputs["Distance"].default_value = 0.03
_pt.links.new(_pn.outputs["Distance"], _pb.inputs["Height"])
_pt.links.new(_pb.outputs["Normal"], node_of(M_PARTS, "BSDF_PRINCIPLED").inputs["Normal"])


def lathe(name, profile, material, seg=72, parent=None, loc=(0, 0, 0)):
    """(반지름, 높이) 윤곽을 한 바퀴 돌려 만든 회전체."""
    verts, faces = [], []
    n = len(profile)
    for k in range(seg):
        a = math.tau * k / seg
        for r, z in profile:
            verts.append((r * math.cos(a), r * math.sin(a), z))
    for k in range(seg):
        k2 = (k + 1) % seg
        for i in range(n - 1):
            faces.append((k * n + i, k2 * n + i, k2 * n + i + 1, k * n + i + 1))
    obj = cv.mesh_object(name, verts, faces, material, smooth=False)
    obj.location = loc
    if parent is not None:
        obj.parent = parent
    smooth(obj, 0.9)
    return obj


def crate_at(pos, size, yaw=0.0, parent=None, fill=True):
    """속이 빈 플라스틱 상자(테두리·보강 리브·안에 담긴 부품). pos·size 는 설계도 기준."""
    w, h, d = size
    root = cv.empty("crate", B(pos))
    root.rotation_euler = (0, 0, yaw)
    if parent is not None:
        root.parent = parent
    t = 0.022
    bx((0, 0, -h / 2 + 0.012), (w - 0.01, d - 0.01, 0.024), M_PLASTIC, root, bevel=0.004)
    for sgn in (-1, 1):
        bx((sgn * (w / 2 - t / 2), 0, 0), (t, d, h), M_PLASTIC, root, bevel=0.006)
        bx((0, sgn * (d / 2 - t / 2), 0), (w, t, h), M_PLASTIC, root, bevel=0.006)
        bx((sgn * (w / 2 + 0.004), 0, h / 2 - 0.028), (0.03, d + 0.02, 0.05), M_PLASTIC, root, bevel=0.006)
        bx((0, sgn * (d / 2 + 0.004), h / 2 - 0.028), (w + 0.02, 0.03, 0.05), M_PLASTIC, root, bevel=0.006)
        for k in (-1, 0, 1):
            bx((k * w * 0.28, sgn * (d / 2 + 0.003), -0.03), (0.03, 0.012, h - 0.12), M_PLASTIC, root, bevel=0.003)
            bx((sgn * (w / 2 + 0.003), k * d * 0.28, -0.03), (0.012, 0.03, h - 0.12), M_PLASTIC, root, bevel=0.003)
        bx((sgn * (w / 2 + 0.001), 0, h / 2 - 0.1), (0.008, min(0.16, d * 0.3), 0.035), M_DARK, root, bevel=0)
    if fill:
        bx((0, 0, -h / 2 + 0.024 + h * 0.31), (w - 0.05, d - 0.05, h * 0.62), M_PARTS, root, bevel=0.01)
    return root


def pallet_at(pos, size, yaw=0.0, parent=None):
    """플라스틱 팔레트: 윗판 + 발 아홉 개 + 아래 살."""
    w, h, d = size
    root = cv.empty("pallet", B(pos))
    root.rotation_euler = (0, 0, yaw)
    if parent is not None:
        root.parent = parent
    bx((0, 0, h / 2 - 0.022), (w, d, 0.044), M_PALLET, root, bevel=0.008)
    for i in range(7):
        bx((-w / 2 + (i + 0.5) * w / 7, 0, h / 2 + 0.001), (w / 7 - 0.03, d - 0.06, 0.004), M_PALLET, root, bevel=0)
    for ix in (-1, 0, 1):
        for iy in (-1, 0, 1):
            bx((ix * (w / 2 - 0.09), iy * (d / 2 - 0.09), -0.01), (0.16, 0.16, h - 0.07), M_PALLET, root, bevel=0.01)
        bx((ix * (w / 2 - 0.09), 0, -h / 2 + 0.014), (0.14, d, 0.028), M_PALLET, root, bevel=0.004)
    return root

M_MESH = pbr("WireMesh", "#1D1F22", 0.6, 0.5)
mt = M_MESH.node_tree
mco = mt.nodes.new("ShaderNodeTexCoord")
msep = mt.nodes.new("ShaderNodeSeparateXYZ")
mt.links.new(mco.outputs["Object"], msep.inputs["Vector"])
lines_ = []
for axis_ in ("X", "Y"):
    mul = mt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 12.0
    fr = mt.nodes.new("ShaderNodeMath")
    fr.operation = "FRACT"
    lt = mt.nodes.new("ShaderNodeMath")
    lt.operation = "LESS_THAN"
    lt.inputs[1].default_value = 0.16
    mt.links.new(msep.outputs[axis_], mul.inputs[0])
    mt.links.new(mul.outputs[0], fr.inputs[0])
    mt.links.new(fr.outputs[0], lt.inputs[0])
    lines_.append(lt)
mx = mt.nodes.new("ShaderNodeMath")
mx.operation = "MAXIMUM"
mt.links.new(lines_[0].outputs[0], mx.inputs[0])
mt.links.new(lines_[1].outputs[0], mx.inputs[1])
mt.links.new(mx.outputs[0], node_of(M_MESH, "BSDF_PRINCIPLED").inputs["Alpha"])
set_blend(M_MESH)

# --------------------------------------------------------------------------- 잔손질 모형(설계도 line3d.props 를 보고 단순 도형 대신 구체적인 설비를 세운다)
PROPS = L3.get("props", []) if DETAIL else []
ROBOTS = []


def build_robot(p):
    """6축 산업용 로봇. 받침-선회축(J1)-어깨(J2)-팔꿈치(J3)-손목 순으로 엮어 프레임마다 자세를 잡는다.
    heavy=True 면 대형(200kg급) 로봇답게 받침대, 균형 실린더, 팔 위 중계함, 배선 다발을 더한다. color: orange | white."""
    bxs, _, bzs = p["base"]
    sh, L1, L2 = p.get("shoulder_y", 0.86), p["l1"], p["l2"]
    heavy, rz = bool(p.get("heavy")), float(p.get("riser", 0.0))
    MB = M_IVORY if p.get("color") == "white" else M_ORANGE  # 몸통 도장
    floor0 = cv.empty(p["id"] + "_floor", B((bxs, 0, bzs)))
    base = child(p["id"] + "_base", (0, 0, rz), floor0)
    if rz > 0:  # 받침대(라이저): 두꺼운 철판 상자 + 바닥판 + 앵커 볼트 + 보강 리브
        bx((0, 0, 0.012), (1.24, 1.24, 0.024), M_JIG, floor0, bevel=0.004)
        bx((0, 0, rz / 2 + 0.01), (0.98, 0.98, rz - 0.02), M_CREAM, floor0, bevel=0.01)
        for a_ in range(4):
            ca, sa = math.cos(a_ * math.pi / 2), math.sin(a_ * math.pi / 2)
            bx((ca * 0.55, sa * 0.55, 0.1), (0.14 if ca else 0.02, 0.02 if ca else 0.14, 0.16), M_CREAM, floor0, bevel=0.003)
            cy((0.56 * (ca - sa), 0.56 * (sa + ca), 0.035), 0.022, 0.03, M_STEEL, parent=floor0, verts=6)
    bx((0, 0, 0.03), (0.96, 0.96, 0.06), M_DARK, base, bevel=0.01)
    for sx_ in (-0.4, 0.4):
        for sy_ in (-0.4, 0.4):
            cy((sx_, sy_, 0.07), 0.03, 0.03, M_STEEL, parent=base, verts=6)
    cy((0, 0, 0.16), 0.37, 0.2, MB, parent=base)
    if p.get("renewed"):
        cy((0, 0, 0.275), 0.385, 0.05, M_BLUE, parent=base)
        bx((0, -0.38, 0.16), (0.3, 0.02, 0.12), M_BLUE, base, bevel=0.004)
    # 로봇 제어기(뒤쪽 울타리 앞)와 교시 조작기, 바닥 배선 덮개
    ctl = child(p["id"] + "_ctl", (0.82, 0.74, 0), floor0)
    bx((0, 0, 0.05), (0.56, 0.5, 0.1), M_DARK, ctl, bevel=0.004)
    bx((0, 0, 0.52), (0.54, 0.48, 0.84), M_CAB, ctl, bevel=0.012)
    bx((0, -0.243, 0.52), (0.44, 0.006, 0.7), M_DARK, ctl, bevel=0)
    bx((0, -0.248, 0.52), (0.42, 0.006, 0.68), M_CAB, ctl, bevel=0.004)
    bx((0.15, -0.262, 0.55), (0.02, 0.025, 0.12), M_DARK, ctl, bevel=0.004)
    cy((-0.12, -0.258, 0.8), 0.028, 0.02, pbr(p["id"] + "_estop", "#D9534F", 0.0, 0.4), axis="Y", parent=ctl, verts=16)
    bx((-0.12, -0.27, 0.62), (0.16, 0.035, 0.11), M_DARK, ctl, bevel=0.01)
    bx((-0.12, -0.29, 0.63), (0.11, 0.004, 0.07), M_SCREEN, ctl, bevel=0)
    bx((0.41, 0.37, 0.02), (0.84, 0.14, 0.035), M_PLATE, floor0, bevel=0.006)
    bx((0, 0.56, 0.02), (0.14, 0.26, 0.035), M_PLATE, floor0, bevel=0.006)
    j1 = child(p["id"] + "_j1", (0, 0, 0.26), base)
    cy((0, 0, 0.19), 0.31, 0.38, MB, parent=j1)
    bx((-0.1, 0, 0.47), (0.56, 0.44, 0.3), MB, j1, bevel=0.06)
    cy((-0.42, 0, 0.44), 0.13, 0.26, M_DARK, axis="X", parent=j1)
    if heavy:  # 선회 몸통 옆의 모터 덮개와 배선 인입구, 뒤쪽 균형추 받침
        cy((0.05, 0.25, 0.3), 0.1, 0.2, M_DARK, axis="Y", parent=j1)
        bx((-0.36, 0, 0.2), (0.2, 0.36, 0.22), MB, j1, bevel=0.03)
        cy((-0.3, -0.2, 0.12), 0.05, 0.3, M_RUBBER, axis="X", parent=j1, verts=14)
    j2 = child(p["id"] + "_j2", (0, 0, sh - 0.26), j1)
    cy((0, 0, 0), 0.23, 0.56, MB, axis="Y", parent=j2)
    cy((0, 0.34, 0), 0.15, 0.16, M_DARK, axis="Y", parent=j2)
    cy((0, -0.3, 0), 0.19, 0.04, M_DARK, axis="Y", parent=j2)
    bx((0, 0, L1 / 2), (0.2, 0.3, L1), MB, j2, bevel=0.06)
    bx((0.0, 0.16, L1 / 2), (0.12, 0.03, L1 * 0.7), M_DARK, j2, bevel=0.01)
    cy((-0.14, -0.1, L1 / 2), 0.034, L1 * 0.92, M_RUBBER, parent=j2, verts=12)
    if heavy:  # 아래팔 옆의 균형 실린더(스프링 밸런서)와 노란 배선
        cy((-0.2, 0.19, L1 * 0.3), 0.085, L1 * 0.62, M_DARK, parent=j2, verts=24)
        cy((-0.2, 0.19, L1 * 0.72), 0.03, L1 * 0.3, M_STEEL, parent=j2, verts=12)
        cy((-0.2, 0.19, -0.04), 0.06, 0.1, MB, axis="Y", parent=j2, verts=16)
        cy((0.13, -0.13, L1 / 2), 0.014, L1 * 0.96, M_HOSE_Y, parent=j2, verts=8)
        cy((0.105, -0.16, L1 / 2), 0.045, L1 * 0.86, M_RUBBER, parent=j2, verts=14)
        bx((0, -0.158, L1 * 0.55), (0.14, 0.012, 0.09), pbr(p["id"] + "_plate", "#ECE9DF", 0.0, 0.5), j2, bevel=0)
    j3 = child(p["id"] + "_j3", (0, 0, L1), j2)
    cy((0, 0, 0), 0.2, 0.5, MB, axis="Y", parent=j3)
    cy((0, -0.31, 0), 0.13, 0.14, M_DARK, axis="Y", parent=j3)
    bx((0.18, 0, 0.03), (0.5, 0.28, 0.27), MB, j3, bevel=0.06)
    cy((L2 * 0.62, 0, 0), 0.095, L2 * 0.72, MB, axis="X", parent=j3)
    cy((L2 * 0.5, -0.12, 0.13), 0.03, L2 * 0.8, M_RUBBER, axis="X", parent=j3, verts=12)
    cy((L2 - 0.03, 0, 0), 0.115, 0.14, M_DARK, axis="X", parent=j3)
    if heavy:  # 위팔 뒤의 손목 모터 세 개, 팔 위 중계함(용접 타이머·밸브), 손목까지 가는 배선 다발
        for k_, (yy, zz) in enumerate(((-0.09, 0.08), (0.09, 0.08), (0, -0.07))):
            cy((-0.2, yy, zz), 0.062, 0.26, M_DARK, axis="X", parent=j3, verts=18)
            cy((-0.335, yy, zz), 0.05, 0.02, pbr(f"{p['id']}_cap{k_}", "#B6352B", 0.0, 0.45), axis="X", parent=j3, verts=18)
        bx((0.2, 0.0, 0.29), (0.36, 0.3, 0.24), M_CAB, j3, bevel=0.015)
        bx((0.2, -0.152, 0.29), (0.26, 0.006, 0.15), M_DARK, j3, bevel=0)
        cy((L2 * 0.6, 0.11, 0.15), 0.05, L2 * 0.66, M_RUBBER, axis="X", parent=j3, verts=14)
        cy((L2 * 0.6, 0.17, 0.11), 0.013, L2 * 0.7, M_HOSE_Y, axis="X", parent=j3, verts=8)
        cy((L2 * 0.6, 0.05, 0.19), 0.011, L2 * 0.7, M_HOSE_B, axis="X", parent=j3, verts=8)
        for k_ in range(3):
            bx((L2 * (0.36 + 0.24 * k_), 0.11, 0.12), (0.03, 0.14, 0.1), M_DARK, j3, bevel=0.004)
    wr = child(p["id"] + "_wrist", (L2, 0, 0), j3)
    cy((0, 0, -0.04), 0.09, 0.06, M_STEEL, parent=wr)
    tool, carried = p.get("tool", "spot"), None
    if tool == "spot" and heavy:  # 대형 스폿 용접 건: 변압기 상자 + 가압 실린더 + 구리 암과 전극, 냉각수·케이블
        bx((0, 0, -0.15), (0.2, 0.24, 0.18), M_DARK, wr, bevel=0.02)
        bx((-0.2, 0, -0.36), (0.3, 0.3, 0.36), M_DARK, wr, bevel=0.03)
        bx((-0.2, -0.155, -0.34), (0.2, 0.01, 0.12), M_YELLOW, wr, bevel=0)
        bx((-0.2, 0.155, -0.4), (0.18, 0.01, 0.06), pbr(p["id"] + "_gunplate", "#ECE9DF", 0.0, 0.5), wr, bevel=0)
        cy((0.03, 0, -0.36), 0.07, 0.3, M_STEEL, parent=wr)
        cy((0.03, 0, -0.19), 0.085, 0.05, M_DARK, parent=wr)
        bx((0.03, 0, -0.55), (0.09, 0.07, 0.12), M_COPPER, wr, bevel=0.01)
        cy((0.03, 0, -0.65), 0.026, 0.12, M_COPPER, parent=wr)
        cy((0.03, 0, -0.725), 0.016, 0.05, M_COPPER, parent=wr)
        bx((-0.07, 0, -0.56), (0.16, 0.05, 0.035), M_COPPER, wr, bevel=0.006)
        cy((-0.05, 0.12, -0.2), 0.026, 0.36, M_RUBBER, parent=wr, verts=10)
        cy((-0.1, -0.11, -0.2), 0.012, 0.34, M_HOSE_B, parent=wr, verts=8)
        cy((-0.14, -0.11, -0.2), 0.012, 0.34, pbr(p["id"] + "_hose_r", "#B6352B", 0.0, 0.45), parent=wr, verts=8)
        tool_len, tip_x = 0.75, 0.03
    elif tool == "spot":  # 스폿 용접 건: 변압기 + 가압 실린더 + 구리 전극
        bx((0, 0, -0.14), (0.16, 0.2, 0.16), M_DARK, wr, bevel=0.02)
        bx((-0.15, 0, -0.3), (0.24, 0.26, 0.3), M_DARK, wr, bevel=0.03)
        bx((-0.15, -0.135, -0.3), (0.16, 0.01, 0.1), M_YELLOW, wr, bevel=0)
        cy((0.02, 0, -0.3), 0.055, 0.24, M_STEEL, parent=wr)
        cy((0.02, 0, -0.47), 0.03, 0.14, M_STEEL, parent=wr)
        cy((0.02, 0, -0.57), 0.017, 0.08, M_COPPER, parent=wr)
        cy((-0.02, 0.1, -0.2), 0.02, 0.3, M_RUBBER, parent=wr, verts=10)
        tool_len, tip_x = 0.61, 0.02
    elif tool == "stud":  # 스터드 용접 건
        cy((0, 0, -0.26), 0.065, 0.4, M_DARK, parent=wr)
        bx((0, -0.09, -0.2), (0.12, 0.08, 0.16), M_YELLOW, wr, bevel=0.01)
        cy((0, 0, -0.5), 0.03, 0.1, M_STEEL, parent=wr)
        cy((0, 0, -0.575), 0.012, 0.06, M_COPPER, parent=wr)
        cy((0.05, 0.06, -0.2), 0.018, 0.34, M_RUBBER, parent=wr, verts=10)
        if heavy:  # 스터드 볼트 공급 호스와 건 받침
            bx((0, 0, -0.1), (0.2, 0.2, 0.1), M_DARK, wr, bevel=0.02)
            cy((-0.07, -0.05, -0.2), 0.022, 0.36, M_HOSE_B, parent=wr, verts=10)
        tool_len, tip_x = 0.6, 0.0
    elif tool == "co2":  # CO2 용접 토치 + 팔 위의 와이어 송급기
        cy((0, 0, -0.2), 0.045, 0.3, M_DARK, parent=wr)
        cy((0.04, 0, -0.44), 0.022, 0.22, M_DARK, parent=wr, rot=(0, -0.35, 0))
        cy((0.085, 0, -0.565), 0.02, 0.07, M_COPPER, parent=wr, rot=(0, -0.35, 0))
        bx((L2 * 0.45, 0.2, 0.2 if not heavy else -0.02), (0.32, 0.14, 0.22), M_BLUE, j3, bevel=0.02)
        cy((L2 * 0.45, 0.28, 0.2 if not heavy else -0.02), 0.09, 0.02, M_DARK, axis="Y", parent=j3)
        tool_len, tip_x = 0.6, 0.1
    elif tool == "frame":  # 틀형 그리퍼: 알루미늄 각관 틀 + 공압 클램프 + 위치 핀. 차체 판을 잡아 옮긴다.
        bx((0, 0, -0.12), (0.2, 0.2, 0.18), M_DARK, wr, bevel=0.02)
        bx((0, 0, -0.23), (0.34, 0.34, 0.03), M_STEEL, wr, bevel=0.004)
        fw, fd, fz = 1.36, 0.86, -0.28
        for sy_ in (-fd / 2, 0.0, fd / 2):
            bx((0, sy_, fz), (fw, 0.06, 0.06), M_ALU, wr, bevel=0.005)
        for sx_ in (-fw / 2, -fw / 6, fw / 6, fw / 2):
            bx((sx_, 0, fz), (0.06, fd + 0.06, 0.06), M_ALU, wr, bevel=0.005)
        for sx_ in (-fw / 2, fw / 2):
            for sy_ in (-fd / 2 + 0.08, fd / 2 - 0.08):
                sgn = 1 if sx_ > 0 else -1
                bx((sx_, sy_, fz - 0.08), (0.1, 0.09, 0.14), M_DARK, wr, bevel=0.008)
                cy((sx_ + sgn * 0.02, sy_, fz + 0.1), 0.035, 0.17, M_YELLOW, parent=wr, verts=16)
                bx((sx_ - sgn * 0.07, sy_, fz - 0.15), (0.16, 0.035, 0.028), M_STEEL, wr, bevel=0.004)
        for sx_ in (-fw / 6, fw / 6):
            cy((sx_, 0, fz - 0.08), 0.014, 0.12, M_STEEL, parent=wr, verts=10)
        cy((0.1, 0.2, fz + 0.06), 0.012, 0.5, M_HOSE_B, axis="X", parent=wr, verts=8)
        bx((0.22, -0.2, fz + 0.07), (0.16, 0.1, 0.08), M_BLUE, wr, bevel=0.008)
        carried = panel_mesh(p["id"] + "_carried", 1.25, 0.8, hump=False)
        carried.location = (0, 0, fz - 0.165)
        carried.parent = wr
        tool_len, tip_x = 0.45, 0.0
    else:  # 핸들링 그리퍼(흡착 컵 네 개)와 들고 있는 판
        bx((0, 0, -0.13), (0.12, 0.12, 0.2), M_DARK, wr, bevel=0.02)
        bx((0, 0, -0.24), (1.0, 0.07, 0.06), M_STEEL, wr, bevel=0.01)
        bx((0, 0, -0.24), (0.07, 0.72, 0.06), M_STEEL, wr, bevel=0.01)
        for sx_ in (-0.42, 0.42):
            for sy_ in (-0.3, 0.3):
                cy((sx_, sy_, -0.3), 0.045, 0.06, M_RUBBER, parent=wr, verts=16)
                bx((sx_, sy_ / 2, -0.24), (0.05, abs(sy_), 0.04), M_STEEL, wr, bevel=0.005)
        carried = panel_mesh(p["id"] + "_carried", 1.2, 0.82, hump=False)
        carried.location = (0, 0, -0.345)
        carried.parent = wr
        tool_len, tip_x = 0.35, 0.0
    sparks, lamp = [], None
    if tool in ("spot", "stud", "co2"):
        col = "#CFE6FF" if tool == "co2" else "#FFD9A0"
        sm = pbr(p["id"] + "_spark", col, 0.0, 0.3, emission=60.0)
        for i_ in range(12):
            bpy.ops.mesh.primitive_ico_sphere_add(radius=0.012 + 0.006 * (i_ % 3), subdivisions=1, location=(0, 0, -50))
            o = bpy.context.active_object
            o.data.materials.append(sm)
            sparks.append(o)
        ld = bpy.data.lights.new(p["id"] + "_arc", "POINT")
        ld.color = (0.62, 0.8, 1.0) if tool == "co2" else (1.0, 0.62, 0.28)
        ld.shadow_soft_size = 0.05
        ld.use_shadow = False
        lamp = bpy.data.objects.new(p["id"] + "_arc", ld)
        scene.collection.objects.link(lamp)
    ROBOTS.append(dict(p=p, base=(bxs, -bzs), j1=j1, j2=j2, j3=j3, wr=wr, sh=sh + rz, L1=L1, L2=L2, tool="grip" if tool == "frame" else tool, tool_len=tool_len, tip_x=tip_x, sparks=sparks, lamp=lamp, carried=carried))


def panel_mesh(name, w, d, hump=True):
    """프레스로 찍은 차체 판: 가운데 터널과 보강 비드가 있는 아연도금 강판."""
    nx, ny = 54, 36
    verts, faces = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x = (i / nx - 0.5) * w
            y = (j / ny - 0.5) * d
            z = 0.0
            if hump:
                z += 0.085 * math.exp(-((y / 0.15) ** 4))
            edge = min(0.5 * w - abs(x), 0.5 * d - abs(y))
            bead = max(0.0, math.cos(2 * math.pi * x / 0.3)) ** 6 * 0.012
            if abs(y) > 0.2 and edge > 0.06:
                z += bead
            z += 0.01 * max(0.0, math.cos(2 * math.pi * (y - 0.33) / 0.5)) ** 8 if edge > 0.08 else 0.0
            if edge < 0.03:
                z -= 0.02 * (1 - edge / 0.03)
            verts.append((x, y, z))
    for j in range(ny):
        for i in range(nx):
            a_ = j * (nx + 1) + i
            faces.append((a_, a_ + 1, a_ + nx + 2, a_ + nx + 1))
    return cv.mesh_object(name, verts, faces, M_SHEET, smooth=True)


def build_jig(p):
    """용접 지그: 각관 틀 + 윗판 + 받침 블록 + 공압 클램프 + 차체 판."""
    cx, _, cz = p["pos"]
    w, d = p.get("size", [1.7, 1.2])
    root = cv.empty("jig", B((cx, 0, cz)))
    for sx_ in (-w / 2 + 0.06, w / 2 - 0.06):
        for sy_ in (-d / 2 + 0.06, d / 2 - 0.06):
            bx((sx_, sy_, 0.3), (0.09, 0.09, 0.6), M_JIG, root, bevel=0.008)
            bx((sx_, sy_, 0.012), (0.18, 0.18, 0.024), M_JIG, root, bevel=0.004)
    for sy_ in (-d / 2 + 0.06, d / 2 - 0.06):
        bx((0, sy_, 0.16), (w - 0.2, 0.07, 0.07), M_JIG, root, bevel=0.006)
        bx((0, sy_, 0.56), (w - 0.2, 0.07, 0.07), M_JIG, root, bevel=0.006)
    for sx_ in (-w / 2 + 0.06, w / 2 - 0.06):
        bx((sx_, 0, 0.16), (0.07, d - 0.2, 0.07), M_JIG, root, bevel=0.006)
    bx((0, 0, 0.62), (w, d, 0.045), M_PLATE, root, bevel=0.006)
    pw, pd = w - 0.34, d - 0.26
    for sx_ in (-pw / 2 + 0.12, 0, pw / 2 - 0.12):
        for sy_ in (-pd / 2 + 0.1, pd / 2 - 0.1):
            bx((sx_, sy_, 0.675), (0.07, 0.07, 0.07), M_JIG, root, bevel=0.006)
            cy((sx_, sy_, 0.715), 0.012, 0.03, M_STEEL, parent=root, verts=12)
    for sx_ in (-pw / 2 - 0.06, pw / 2 + 0.06):  # 양옆 클램프
        sgn = 1 if sx_ > 0 else -1
        for sy_ in (-pd / 2 + 0.16, pd / 2 - 0.16):
            bx((sx_, sy_, 0.7), (0.09, 0.1, 0.12), M_JIG, root, bevel=0.008)
            cy((sx_ + sgn * 0.02, sy_, 0.84), 0.04, 0.2, M_YELLOW, parent=root, rot=(0, sgn * 0.25, 0))
            bx((sx_ - sgn * 0.07, sy_, 0.775), (0.18, 0.04, 0.03), M_STEEL, root, bevel=0.004)
            cy((sx_ - sgn * 0.14, sy_, 0.757), 0.015, 0.03, M_STEEL, parent=root, verts=12)
    sheet = panel_mesh("panel", pw, pd, hump=p.get("hump", True))
    sheet.location = (0, 0, 0.722)
    sheet.parent = root
    if p.get("heavy"):  # 현장 지그답게: 앞뒤 클램프 열, 위치 핀 기둥, 밸브 함과 공압 호스, 바닥 고정판, 케이블 덕트
        for sy_ in (-pd / 2 - 0.05, pd / 2 + 0.05):
            sgn = 1 if sy_ > 0 else -1
            for sx_ in (-pw / 2 + 0.2, 0.0, pw / 2 - 0.2):
                bx((sx_, sy_, 0.72), (0.1, 0.09, 0.16), M_CREAM, root, bevel=0.008)
                cy((sx_, sy_ + sgn * 0.03, 0.9), 0.036, 0.2, M_YELLOW, parent=root, rot=(-sgn * 0.3, 0, 0), verts=16)
                bx((sx_, sy_ - sgn * 0.08, 0.812), (0.04, 0.2, 0.03), M_STEEL, root, bevel=0.004)
                cy((sx_, sy_ - sgn * 0.16, 0.79), 0.015, 0.035, M_COPPER, parent=root, verts=10)
                cy((sx_ + 0.03, sy_ + sgn * 0.05, 0.7), 0.006, 0.3, M_HOSE_B, parent=root, verts=6)
        for sx_ in (-pw / 2 + 0.42, pw / 2 - 0.42):
            cy((sx_, 0, 0.7), 0.03, 0.1, M_STEEL, parent=root, verts=14)
        bx((w / 2 - 0.22, -d / 2 - 0.03, 0.4), (0.3, 0.07, 0.2), M_BLUE, root, bevel=0.01)
        bx((-w / 2 + 0.3, -d / 2 - 0.02, 0.42), (0.22, 0.05, 0.14), M_CAB, root, bevel=0.008)
        for k_ in range(5):
            cy((w / 2 - 0.34 + k_ * 0.06, -d / 2 - 0.05, 0.53), 0.007, 0.08, M_HOSE_B, parent=root, verts=6)
        bx((0, d / 2 + 0.16, 0.04), (w + 0.5, 0.12, 0.07), M_PLATE, root, bevel=0.006)
        for sx_ in (-w / 2 - 0.02, w / 2 + 0.02):
            bx((sx_, 0, 0.012), (0.22, d + 0.2, 0.024), M_JIG, root, bevel=0.004)


def build_fence(p):
    """안전 울타리: 노란 기둥 + 아래는 노란 철판, 위는 검은 철망."""
    h = p.get("h", 2.0)
    mesh_m = M_MESH_Y if p.get("style") == "yellow" else M_MESH
    for (xa, za), (xb, zb) in p["segments"]:
        length = math.hypot(xb - xa, zb - za)
        n = max(1, round(length / 1.9))
        ang = math.atan2(-(zb - za), xb - xa)
        for i_ in range(n + 1):
            u = i_ / n
            px_, pz_ = xa + (xb - xa) * u, za + (zb - za) * u
            bx((px_, -pz_, h / 2), (0.06, 0.06, h), M_YELLOW, bevel=0.006)
            bx((px_, -pz_, 0.006), (0.16, 0.16, 0.012), M_YELLOW, bevel=0.002)
        for i_ in range(n):
            u = (i_ + 0.5) / n
            px_, pz_ = xa + (xb - xa) * u, za + (zb - za) * u
            seg = length / n - 0.07
            bpy.ops.mesh.primitive_plane_add(size=1, location=(px_, -pz_, (0.16 + h - 0.03) / 2), rotation=(math.pi / 2, 0, ang))
            m_ = bpy.context.active_object
            m_.scale = (seg, h - 0.19, 1)
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            m_.data.materials.append(mesh_m)
            for zz in ((0.16, h - 0.03) if h < 1.5 else (0.16, 1.02, h - 0.03)):
                bx((px_, -pz_, zz), (seg, 0.03, 0.03), M_YELLOW, bevel=0.003, rot=(0, 0, ang))


def build_cabinet(p):
    """제어반: 문 두 짝, 손잡이, 통풍구, 화면, 경광등."""
    cx, _, cz = p["pos"]
    w, h, d = p.get("size", [0.9, 1.9, 0.5])
    root = cv.empty("cab", B((cx, 0, cz)))
    bx((0, 0, 0.05), (w, d, 0.1), M_DARK, root, bevel=0.004)
    bx((0, 0, 0.1 + (h - 0.1) / 2), (w, d, h - 0.1), M_CAB, root, bevel=0.012)
    fy = -d / 2 - 0.004
    bx((0, fy, 0.1 + (h - 0.1) / 2), (0.008, 0.004, h - 0.16), M_DARK, root, bevel=0)
    for sx_ in (-0.05, 0.05):
        bx((sx_, fy - 0.012, h * 0.5), (0.02, 0.03, 0.14), M_DARK, root, bevel=0.004)
    for sx_ in (-w / 4, w / 4):
        for k_ in range(5):
            bx((sx_, fy, 0.3 + k_ * 0.035), (w * 0.3, 0.004, 0.012), M_DARK, root, bevel=0)
    bx((-w / 4, fy - 0.004, h * 0.74), (w * 0.34, 0.012, 0.22), M_DARK, root, bevel=0.004)
    bx((-w / 4, fy - 0.011, h * 0.74), (w * 0.3, 0.004, 0.18), M_SCREEN, root, bevel=0)
    for k_, colr in enumerate(("#D9534F", "#58C776", "#F2C230")):
        cy((w / 4 - 0.07 + k_ * 0.07, fy - 0.01, h * 0.76), 0.022, 0.02, pbr(f"btn{cx}{k_}", colr, 0.0, 0.4, emission=1.5 if k_ == 1 else 0.0), axis="Y", parent=root, verts=16)
    bx((w / 4, fy - 0.004, h * 0.66), (0.2, 0.004, 0.06), pbr(f"plate{cx}", "#F4F3EF", 0.0, 0.5), root, bevel=0)
    if p.get("tower", True):
        tx = w / 2 - 0.15
        cy((tx, 0, h + 0.13), 0.018, 0.26, M_STEEL, parent=root, verts=12)
        for k_, (colr, em) in enumerate((("#D9534F", 0.0), ("#F2C230", 0.0), ("#58C776", 6.0))):
            cy((tx, 0, h + 0.31 + k_ * 0.1), 0.05, 0.095, pbr(f"tw{cx}{k_}", colr, 0.0, 0.25, emission=em), parent=root, verts=24)
        cy((tx, 0, h + 0.61), 0.052, 0.02, M_DARK, parent=root, verts=24)


def build_cobot(p):
    """협동로봇(관절마다 둥근 통이 달린 6축 팔). 집어 옮기기(pick) 또는 눌러 작업하기(press)."""
    bxs, mount, bzs = p["base"]
    sh, L1, L2 = p["shoulder_y"], p["l1"], p["l2"]
    cap = paint(p["id"] + "_cap", p.get("accent", "#3E7BD6"), 0.35, 0.5)
    base = cv.empty(p["id"] + "_base", B((bxs, 0, bzs)))
    cy((0, 0, mount + 0.012), 0.125, 0.024, M_DARK, parent=base)
    for k in range(6):
        cy((0.105 * math.cos(k * math.tau / 6), 0.105 * math.sin(k * math.tau / 6), mount + 0.028), 0.012, 0.012, M_STEEL, parent=base, verts=6)
    cy((0, 0, mount + 0.085), 0.092, 0.13, M_COBOT, parent=base)
    cy((0, 0, mount + 0.152), 0.095, 0.012, cap, parent=base)
    j1 = child(p["id"] + "_j1", (0, 0, mount), base)
    cy((0, 0, (0.16 + sh - mount) / 2), 0.085, max(0.04, sh - mount - 0.14), M_COBOT, parent=j1)
    j2 = child(p["id"] + "_j2", (0, 0, sh - mount), j1)
    cy((0, -0.07, 0), 0.09, 0.3, M_COBOT, axis="Y", parent=j2)
    for yy in (0.085, -0.225):
        cy((0, yy, 0), 0.082, 0.018, cap, axis="Y", parent=j2)
    cy((0, -0.15, L1 / 2), 0.06, L1, M_COBOT, parent=j2)
    j3 = child(p["id"] + "_j3", (0, 0, L1), j2)
    cy((0, -0.075, 0), 0.076, 0.28, M_COBOT, axis="Y", parent=j3)
    for yy in (0.07, -0.22):
        cy((0, yy, 0), 0.07, 0.016, cap, axis="Y", parent=j3)
    cy((L2 / 2, 0, 0), 0.05, L2, M_COBOT, axis="X", parent=j3)
    wr = child(p["id"] + "_wrist", (L2, 0, 0), j3)
    cy((0, -0.03, 0), 0.056, 0.17, M_COBOT, axis="Y", parent=wr)
    cy((0, 0.06, 0), 0.05, 0.014, cap, axis="Y", parent=wr)
    cy((0, 0, -0.075), 0.05, 0.13, M_COBOT, parent=wr)
    cy((0, 0, -0.15), 0.046, 0.02, M_DARK, parent=wr)
    tool, carried = p.get("tool", "vacuum"), None
    if tool == "horn":  # 초음파 융착 혼
        cy((0, 0, -0.25), 0.046, 0.18, M_DARK, parent=wr)
        bx((0, -0.05, -0.22), (0.06, 0.02, 0.08), M_YELLOW, wr, bevel=0.003)
        cy((0, 0, -0.39), 0.03, 0.1, M_STEEL, parent=wr)
        bx((0, 0, -0.46), (0.07, 0.03, 0.04), M_STEEL, wr, bevel=0.004)
        tool_len = 0.48
    elif tool == "screw":  # 서보 스크류 드라이버 + 나사 공급 호스
        cy((0, 0, -0.27), 0.04, 0.22, M_DARK, parent=wr)
        bx((0, -0.06, -0.22), (0.08, 0.05, 0.1), paint(p["id"] + "_feed", "#ED7D31", 0.4, 0.3), wr, bevel=0.008)
        cy((0, 0, -0.44), 0.018, 0.12, M_STEEL, parent=wr)
        cy((0.03, 0.03, -0.25), 0.012, 0.2, M_RUBBER, parent=wr, verts=10)
        tool_len = 0.5
    else:  # 진공 흡착 판
        cy((0, 0, -0.175), 0.03, 0.03, M_STEEL, parent=wr)
        bx((0, 0, -0.195), (0.26, 0.18, 0.02), M_ALU, wr, bevel=0.004)
        for sx_ in (-0.09, 0.09):
            for sy_ in (-0.055, 0.055):
                cy((sx_, sy_, -0.218), 0.028, 0.026, M_RUBBER, parent=wr, verts=16)
        tool_len = 0.23
        if p.get("carry"):
            cw, ch, cd = p["carry"]
            carried = cv.empty(p["id"] + "_carried", (0, 0, -tool_len - ch / 2))
            carried.parent = wr
            sub = crate_at((0, 0, 0), (cw, ch, cd), fill=False)
            sub.location = (0, 0, 0)
            sub.parent = carried
            bx((0, 0, ch / 2 - 0.008), (cw - 0.03, cd - 0.03, 0.012), M_PLASTIC, carried, bevel=0.003)  # 뚜껑
    ROBOTS.append(dict(p=p, base=(bxs, -bzs), j1=j1, j2=j2, j3=j3, wr=wr, sh=sh, L1=L1, L2=L2, tool=tool, tool_len=tool_len, tip_x=0.0, sparks=[], lamp=None, carried=carried))


def build_conveyor(p):
    """벨트 컨베이어: 알루미늄 옆 틀·벨트·끝 롤러·다리·가이드 봉·구동 모터."""
    x0, x1, top, w = p["x0"], p["x1"], p["top"], p["width"]
    yb, L, cxm, bw = -p.get("z", 0.0), x1 - x0, (x0 + x1) / 2, w - 0.12
    for sgn in (-1, 1):
        bx((cxm, yb + sgn * (w / 2 - 0.022), top - 0.06), (L, 0.044, 0.13), M_ALU, bevel=0.005)
        for zz in (top - 0.035, top - 0.085):
            bx((cxm, yb + sgn * (w / 2 + 0.001), zz), (L - 0.03, 0.004, 0.012), M_DARK, bevel=0)
        cy((cxm, yb + sgn * (bw / 2 + 0.02), top + 0.05), 0.008, L - 0.3, M_STEEL, axis="X", verts=10)
        nb = max(2, int(L / 0.9))
        for k in range(nb + 1):
            gx = x0 + 0.2 + (L - 0.4) * k / nb
            bx((gx, yb + sgn * (bw / 2 + 0.03), top + 0.02), (0.02, 0.02, 0.08), M_ALU, bevel=0.003)
    bx((cxm, yb, top - 0.008), (L - 0.1, bw, 0.016), M_BELT, bevel=0.004)
    bx((cxm, yb, top - 0.115), (L - 0.1, bw, 0.012), M_BELT, bevel=0)
    for ex in (x0 + 0.05, x1 - 0.05):
        cy((ex, yb, top - 0.062), 0.054, bw, M_STEEL, axis="Y")
        cy((ex, yb, top - 0.062), 0.02, w + 0.02, M_DARK, axis="Y", verts=16)
    for lx in p.get("legs", []):
        for sgn in (-1, 1):
            bx((lx, yb + sgn * (w / 2 - 0.045), (top - 0.12) / 2), (0.05, 0.05, top - 0.12), M_ALU, bevel=0.005)
            cy((lx, yb + sgn * (w / 2 - 0.045), 0.012), 0.04, 0.024, M_DARK, verts=16)
        bx((lx, yb, 0.24), (0.04, w - 0.1, 0.04), M_ALU, bevel=0.004)
    if p.get("shelf"):
        bx((cxm, yb, p["shelf"]), (L - 0.4, w - 0.18, 0.03), M_ALU, bevel=0.004)
    else:
        for sgn in (-1, 1):
            bx((cxm, yb + sgn * (w / 2 - 0.045), 0.24), (L - 0.3, 0.03, 0.04), M_ALU, bevel=0.004)
    mx = x1 - 0.32  # 구동부(뒤쪽 옆면)
    bx((mx, yb + w / 2 + 0.09, top - 0.15), (0.18, 0.16, 0.2), M_BLUE, bevel=0.015)
    cy((mx, yb + w / 2 + 0.09, top - 0.33), 0.07, 0.2, M_DARK)
    for k in range(5):
        cy((mx, yb + w / 2 + 0.09, top - 0.27 - k * 0.03), 0.076, 0.008, M_DARK, verts=24)
    px_ = x0 + 0.5  # 광전 센서
    bx((px_, yb - w / 2 - 0.02, top + 0.06), (0.03, 0.03, 0.14), M_ALU, bevel=0.003)
    bx((px_, yb - w / 2 + 0.01, top + 0.1), (0.04, 0.03, 0.05), paint("SensorOrange", "#ED7D31", 0.4, 0.3), bevel=0.004)


def build_hopper(p):
    """호퍼: 아래로 좁아지는 철판 통 + 앵글 다리 + 비스듬한 올림 벨트(칸막이 달린)."""
    cx, _, cz = p["pos"]
    W, D = p.get("size", [1.4, 1.3])
    top, out = p.get("top", 2.0), p.get("outlet", 1.02)
    mid = top - 0.32
    root = cv.empty("hopper", B((cx, 0, cz)))
    ox0, ox1, oy = 0.12, 0.62, 0.24  # 배출구(올림 벨트 쪽으로 치우침)
    verts = [(-W / 2, -D / 2, top), (W / 2, -D / 2, top), (W / 2, D / 2, top), (-W / 2, D / 2, top),
             (-W / 2, -D / 2, mid), (W / 2, -D / 2, mid), (W / 2, D / 2, mid), (-W / 2, D / 2, mid),
             (ox0, -oy, out), (ox1, -oy, out), (ox1, oy, out), (ox0, oy, out)]
    faces = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 9, 8), (5, 6, 10, 9), (6, 7, 11, 10), (7, 4, 8, 11)]
    shell = cv.mesh_object("hopper_shell", verts, faces, M_SHEET, smooth=False)
    shell.parent = root
    mod = shell.modifiers.new("Solid", "SOLIDIFY")
    mod.thickness = 0.02
    mod.offset = 0.0
    for sgn in (-1, 1):  # 윗테두리 앵글
        bx((0, sgn * D / 2, top - 0.02), (W + 0.06, 0.05, 0.05), M_JIG, root, bevel=0.005)
        bx((sgn * W / 2, 0, top - 0.02), (0.05, D + 0.06, 0.05), M_JIG, root, bevel=0.005)
        bx((0, sgn * D / 2, mid), (W + 0.04, 0.04, 0.04), M_JIG, root, bevel=0.005)
        bx((sgn * W / 2, 0, mid), (0.04, D + 0.04, 0.04), M_JIG, root, bevel=0.005)
    for sx_ in (-1, 1):
        for sy_ in (-1, 1):
            bx((sx_ * (W / 2 - 0.03), sy_ * (D / 2 - 0.03), mid / 2), (0.06, 0.06, mid), M_JIG, root, bevel=0.006)
            bx((sx_ * (W / 2 - 0.03), sy_ * (D / 2 - 0.03), 0.008), (0.16, 0.16, 0.016), M_JIG, root, bevel=0.003)
        bx((sx_ * (W / 2 - 0.03), 0, 0.45), (0.04, D - 0.1, 0.04), M_JIG, root, bevel=0.004)
        bx((0, sx_ * (D / 2 - 0.03), 0.45), (W - 0.1, 0.04, 0.04), M_JIG, root, bevel=0.004)
    bx((0, 0, mid + 0.14), (W - 0.06, D - 0.06, 0.05), M_PARTS, root, bevel=0)  # 담긴 소재
    # 올림 벨트
    lx0, lz0 = ox0 + 0.1, out - 0.14
    lx1, lz1 = lx0 + p.get("lift_len", 1.1), p.get("lift_top", 1.66)
    ang = math.atan2(lz1 - lz0, lx1 - lx0)
    ln = math.hypot(lx1 - lx0, lz1 - lz0)
    mxl, mzl = (lx0 + lx1) / 2, (lz0 + lz1) / 2
    rot = (0, -ang, 0)
    bx((mxl, 0, mzl), (ln, 0.4, 0.03), M_BELT, root, bevel=0.004, rot=rot)
    for sgn in (-1, 1):
        bx((mxl, sgn * 0.215, mzl + 0.03), (ln + 0.08, 0.02, 0.16), M_SHEET, root, bevel=0.004, rot=rot)
    for k in range(int(ln / 0.17)):
        u = (k + 0.5) / int(ln / 0.17)
        bx((lerp(lx0, lx1, u) - 0.02 * math.sin(ang), 0, lerp(lz0, lz1, u) + 0.03 * math.cos(ang)), (0.015, 0.38, 0.05), M_BELT, root, bevel=0.003, rot=rot)
    for ex, ez in ((lx0, lz0), (lx1, lz1)):
        cy((ex, 0, ez), 0.05, 0.4, M_STEEL, axis="Y", parent=root)
    for sgn in (-1, 1):
        bx((lx1 - 0.2, sgn * 0.2, (lz1 - 0.14) / 2), (0.05, 0.05, lz1 - 0.14), M_JIG, root, bevel=0.005)
    bx((lx1 - 0.2, 0.3, lz1 - 0.2), (0.16, 0.14, 0.16), M_BLUE, root, bevel=0.012)  # 올림 벨트 모터


def build_bowl(p):
    """볼 피더: 진동 구동부(도장) 위에 스테인리스 통. 안쪽 벽에 부품이 타고 오르는 턱이 있다."""
    cx, _, cz = p["pos"]
    R, fl, rim = p.get("r", 1.05), p.get("floor_y", 1.25), p.get("rim_y", 1.48)
    root = cv.empty("bowl", B((cx, 0, cz)))
    cy((0, 0, 0.03), 0.6, 0.06, M_DARK, parent=root)
    cy((0, 0, 0.44), 0.5, 0.76, M_GREENP, parent=root)
    cy((0, 0, 0.84), 0.56, 0.04, M_DARK, parent=root)
    bx((0, -0.5, 0.5), (0.22, 0.03, 0.16), M_CAB, root, bevel=0.004)
    lathe("bowl_shell", [(0.5, 0.86), (R - 0.03, 0.97), (R, 1.02), (R, rim), (R - 0.012, rim + 0.012), (R - 0.03, rim),
                         (R - 0.03, fl + 0.15), (R - 0.1, fl + 0.14), (R - 0.1, fl + 0.07), (R - 0.03, fl + 0.07), (R - 0.03, fl + 0.0),
                         (R - 0.12, fl - 0.02), (0.0, fl - 0.02)], M_SHEET, parent=root)
    for k in range(3):  # 통 바깥 보강 띠와 조임쇠
        a = k * math.tau / 3 + 0.5
        bx(((R + 0.012) * math.cos(a), (R + 0.012) * math.sin(a), 1.2), (0.03, 0.08, 0.3), M_JIG, root, bevel=0.004, rot=(0, 0, a))


def build_stillage(p):
    """철제 적재대(스틸리지): 크림색 각관 틀 + 바닥 받침 + 뒤·옆 살. 안에 프레스 부품(판)을 세워 싣는다.
    fill 0~1 만큼 채운다. 틀·받침·판을 각각 한 덩어리 메시로 만들어 여러 대를 세워도 가볍다."""
    cx, _, cz = p["pos"]
    w, h, d = p.get("size", [1.6, 2.0, 1.2])
    root = cv.empty(p["id"], B((cx, 0, cz)))
    root.rotation_euler = (0, 0, p.get("yaw", 0.0))
    t = 0.06
    fr, base, sheets = [], [], []
    for sx_ in (-w / 2 + t / 2, w / 2 - t / 2):
        for sy_ in (-d / 2 + t / 2, d / 2 - t / 2):
            fr.append(((sx_, sy_, h / 2), (t, t, h), 0.0))
            fr.append(((sx_, sy_, 0.008), (0.14, 0.14, 0.016), 0.0))
        fr.append(((sx_, 0, 0.17), (t, d - t, t), 0.0))
        fr.append(((sx_, 0, h - t / 2), (t, d - t, t), 0.0))
        for zz in (h * 0.4, h * 0.7):
            fr.append(((sx_, 0, zz), (0.04, d - t, 0.04), 0.0))
    for sy_ in (-d / 2 + t / 2, d / 2 - t / 2):
        fr.append(((0, sy_, 0.17), (w - t, t, t), 0.0))
        fr.append(((0, sy_, h - t / 2), (w - t, t, t), 0.0))
    for zz in (h * 0.4, h * 0.7):  # 뒤쪽 가로 살
        fr.append(((0, d / 2 - t / 2, zz), (w - t, 0.04, 0.04), 0.0))
    nb = max(2, round(w / 0.34))
    for k_ in range(1, nb):
        fr.append(((-w / 2 + k_ * w / nb, d / 2 - t / 2, (h + 0.17) / 2), (0.035, 0.035, h - 0.2), 0.0))
    for k_ in range(5):  # 바닥 받침 살
        base.append(((-w / 2 + (k_ + 0.5) * w / 5, 0, 0.19), (0.07, d - t, 0.03), 0.0))
    n = int(round(p.get("fill", 0.0) * max(1, int((w - 0.3) / 0.11))))
    for k_ in range(n):  # 세워 실은 판(조금씩 기울고 높이가 다르다)
        ph_ = min(h - 0.45, 1.0 + 0.2 * ((k_ * 37 + int(cx * 10)) % 4) / 4)
        sheets.append(((-w / 2 + 0.2 + k_ * 0.11, 0.0, 0.21 + ph_ / 2), (0.022, d - 0.22, ph_), 0.05 + 0.03 * (k_ % 3)))
    boxes_mesh(p["id"] + "_frame", fr, M_CREAM, root)
    boxes_mesh(p["id"] + "_base", base, M_JIG, root)
    if sheets:
        boxes_mesh(p["id"] + "_sheets", sheets, M_PRESS, root)
        if not p.get("lite"):
            bx((0, -d / 2 + 0.02, h * 0.72), (0.26, 0.006, 0.18), pbr(p["id"] + "_tag", "#F1EFE6", 0.0, 0.6), root, bevel=0)


M_MESH_Y = pbr("WireMeshYellow", "#D9A916", 0.2, 0.5)
_yt = M_MESH_Y.node_tree
_yc = _yt.nodes.new("ShaderNodeTexCoord")
_ys = _yt.nodes.new("ShaderNodeSeparateXYZ")
_yt.links.new(_yc.outputs["Object"], _ys.inputs["Vector"])
_yl = []
for axis_ in ("X", "Y"):
    _m = _yt.nodes.new("ShaderNodeMath")
    _m.operation = "MULTIPLY"
    _m.inputs[1].default_value = 22.0
    _f = _yt.nodes.new("ShaderNodeMath")
    _f.operation = "FRACT"
    _l = _yt.nodes.new("ShaderNodeMath")
    _l.operation = "LESS_THAN"
    _l.inputs[1].default_value = 0.3
    _yt.links.new(_ys.outputs[axis_], _m.inputs[0])
    _yt.links.new(_m.outputs[0], _f.inputs[0])
    _yt.links.new(_f.outputs[0], _l.inputs[0])
    _yl.append(_l)
_ym = _yt.nodes.new("ShaderNodeMath")
_ym.operation = "MAXIMUM"
_yt.links.new(_yl[0].outputs[0], _ym.inputs[0])
_yt.links.new(_yl[1].outputs[0], _ym.inputs[1])
_yt.links.new(_ym.outputs[0], node_of(M_MESH_Y, "BSDF_PRINCIPLED").inputs["Alpha"])
set_blend(M_MESH_Y)

BUILDERS = {"stillage": build_stillage, "robot6": build_robot, "weldjig": build_jig, "fence": build_fence, "cabinet": build_cabinet,
            "cobot": build_cobot, "conveyor": build_conveyor, "hopper": build_hopper, "bowlfeeder": build_bowl}
skip_props = {p["id"] for p in PROPS if p.get("kind") in BUILDERS}

# --------------------------------------------------------------------------- 라인 모형
nodes, animated = {None: None}, []
for g in L3["groups"]:
    node = cv.empty("grp_" + g["name"], B(g["pivot"]))
    nodes[g["name"]] = node
    animated.append((node, g))
for part in L3["parts"]:
    if part.get("prop") in skip_props:
        continue
    material = mat(part["color"], part.get("emit", 0.0))
    parent = nodes[part.get("g")]
    col_ = part["color"].upper()
    if DETAIL and part["k"] == "box" and col_ == "#2F6FD6" and part["size"][1] >= 0.25 and min(part["size"][0], part["size"][2]) >= 0.3:
        crate_at(part["pos"], part["size"], part.get("yaw", 0.0), parent)
        part["_detailed"] = True
    elif DETAIL and part["k"] == "box" and col_ == "#3B3F45" and part["size"][1] <= 0.2 and min(part["size"][0], part["size"][2]) >= 1.0:
        pallet_at(part["pos"], part["size"], part.get("yaw", 0.0), parent)
    elif part["k"] == "box":
        add_box(B(part["pos"]), part["size"], material, yaw=part.get("yaw", 0.0), parent=parent)
    elif part["k"] == "cyl":
        add_cyl(B(part["pos"]), part["r"], part["h"], material, axis=part.get("axis", "y"), parent=parent)
    else:
        add_sphere(B(part["pos"]), part["r"], material, squash=part.get("squash", 1.0), parent=parent)
for p_ in PROPS:
    if p_.get("kind") in BUILDERS:
        BUILDERS[p_["kind"]](p_)

# 설계도에 없는 잔손질: 컨베이어 양끝 롤러와 옆 가드, 상자 안쪽
conv = next((p for p in L3["parts"] if p["k"] == "box" and p["color"].upper() == "#3A3F47" and p["size"][0] > 3 and p.get("prop") not in skip_props), None)
if conv:
    cx, cy_, cz = conv["pos"]
    half = conv["size"][0] / 2
    steel = mat("#C9CED6")
    for ex in (cx - half - 0.02, cx + half + 0.02):
        add_cyl(B([ex, cy_ - 0.03, cz]), 0.075, conv["size"][2] + 0.12, steel, axis="z")
    for sz_ in (-1, 1):
        add_box(B([cx, cy_ + 0.05, cz + sz_ * (conv["size"][2] / 2 + 0.06)]), [conv["size"][0] + 0.1, 0.07, 0.025], steel)
inner = pbr("CrateInside", "#1E2430", 0.3, 0.6)
for part in L3["parts"]:
    if part["k"] == "box" and part["color"].upper() == "#2F6FD6" and part.get("prop") not in skip_props and not part.get("_detailed"):
        w, h, d = part["size"]
        add_box(B([part["pos"][0], part["pos"][1] + h / 2 - 0.004, part["pos"][2]]), [w - 0.09, 0.012, d - 0.09], inner, yaw=part.get("yaw", 0.0), parent=nodes[part.get("g")], bevel=0)


def smoothstep(a_, b_, x):
    u = min(1.0, max(0.0, (x - a_) / (b_ - a_)))
    return u * u * (3 - 2 * u)


def pose_robots(t, frame_no):
    """로봇마다 용접점으로 내려갔다 올라오는 자세를 잡고, 닿는 순간 불꽃과 빛을 켠다."""
    for R in ROBOTS:
        p = R["p"]
        ph, yaw0, amp = p.get("phase", 0.0), p.get("yaw0", 0.0), p.get("amp", 0.3)
        mode = p.get("mode") or ("grip" if R["tool"] == "grip" else "weld")
        welding = 0.0
        if mode == "grip":  # 지그에서 집어 팔레트 쪽으로 옮긴다
            u = 0.5 + 0.5 * math.sin(t * 0.55 + ph)
            a = yaw0 + p.get("swing", 0.77) * u
            r = lerp(1.5, 2.08, u)
            h = lerp(0.8, 1.5, u) + 0.32 * math.sin(math.pi * u)
            if R["carried"] is not None:
                R["carried"].hide_render = math.cos(t * 0.55 + ph) < 0  # 지그→팔레트로 갈 때만 판을 든다
        elif mode == "pick":  # 한 곳에서 집어 다른 곳에 놓는다(내려가 집고, 들어 옮기고, 내려놓고, 돌아온다)
            s_ = t * p.get("rate", 0.3) + ph / math.tau
            cyc = s_ - math.floor(s_)
            u = smoothstep(0.2, 0.55, cyc) * (1 - smoothstep(0.76, 1.0, cyc))
            d_pick = max(1 - smoothstep(0.0, 0.14, cyc), smoothstep(0.92, 1.0, cyc))
            d_place = smoothstep(0.52, 0.62, cyc) * (1 - smoothstep(0.66, 0.76, cyc))
            a = lerp(p["a_from"], p["a_to"], u)
            r = lerp(p["r_from"], p["r_to"], u) - 0.22 * math.sin(math.pi * u)
            h = lerp(p["h_from"], p["h_to"], u) + p.get("clear", 0.3) * (1 - max(d_pick, d_place))
            if R["carried"] is not None:
                hide = not (0.03 < cyc < 0.63)
                for o in [R["carried"]] + list(R["carried"].children_recursive):
                    o.hide_render = hide
        else:  # weld · press: 점을 옮겨 가며 내려가 작업하고 올라온다
            rate = p.get("rate", 0.5)
            s_ = t * rate + ph * 0.37
            k, cyc = math.floor(s_), s_ - math.floor(s_)
            move = smoothstep(0.62, 0.98, cyc)  # 다음 작업점으로 옮겨 가는 구간
            r0, rv = (1.36, 0.2) if mode == "weld" else (p["r"], p.get("r_var", 0.03))
            a = yaw0 + lerp(amp * math.sin(k * 2.4 + ph), amp * math.sin((k + 1) * 2.4 + ph), move)
            r = lerp(r0 + rv * math.sin(k * 1.7 + 1.0 + ph), r0 + rv * math.sin((k + 1) * 1.7 + 1.0 + ph), move)
            down = smoothstep(0.0, 0.12, cyc) * (1 - smoothstep(0.5, 0.62, cyc))
            if mode == "weld":  # 판의 높이(가운데 터널이 솟아 있다)에 맞춰 공구 끝이 닿게 한다
                ly = (R["base"][1] + r * math.sin(a)) + p.get("reach_z", 0.45)
                top = 0.745 + (0.085 * math.exp(-((ly / 0.15) ** 4)) if p.get("hump", True) else 0.0)
                welding = 1.0 if down > 0.97 else 0.0
            else:
                top = p["h_down"]
            h = lerp(top + p.get("clear", 0.26), top + 0.012, down)
        # 두 마디 역기구학(어깨 높이 sh에서 손목 목표점까지). 공구는 늘 아래를 본다.
        wx, wz = r - R["tip_x"], h + R["tool_len"]
        dx, dz = wx, wz - R["sh"]
        dist = min(R["L1"] + R["L2"] - 0.01, max(abs(R["L1"] - R["L2"]) + 0.01, math.hypot(dx, dz)))
        phi = math.atan2(dx, dz)
        gam = math.acos(max(-1.0, min(1.0, (R["L1"] ** 2 + dist ** 2 - R["L2"] ** 2) / (2 * R["L1"] * dist))))
        b2 = phi - gam
        ex, ez = R["L1"] * math.sin(b2), R["sh"] + R["L1"] * math.cos(b2)
        psi = math.atan2(-(wz - ez), wx - ex)
        R["j1"].rotation_euler = (0, 0, a)
        R["j2"].rotation_euler = (0, b2, 0)
        R["j3"].rotation_euler = (0, psi - b2, 0)
        R["wr"].rotation_euler = (0, -psi, 0)
        if R["lamp"] is None:
            continue
        tipx, tipy, tipz = R["base"][0] + r * math.cos(a), R["base"][1] + r * math.sin(a), h
        co2 = R["tool"] == "co2"
        flash = welding and (co2 or ((t * 2.6 + ph) % 1.0) < 0.42)
        seed = (frame_no * 7919 + int(ph * 1000) * 104729) & 0xFFFFFFF

        def rnd():
            nonlocal seed
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            return seed / 0x7FFFFFFF

        flick = 0.55 + 0.45 * rnd()
        R["lamp"].location = (tipx, tipy, tipz + 0.05)
        R["lamp"].data.energy = (float(os.environ.get("CV_PLATE_ARC", 160)) * (1.3 if co2 else 1.0) * flick) if flash else 0.0
        for o in R["sparks"]:
            if not flash:
                o.location = (0, 0, -50)
                continue
            ang, age = rnd() * math.tau, rnd()
            spd = (0.25 if co2 else 0.55) * (0.4 + rnd())
            o.location = (tipx + math.cos(ang) * spd * age, tipy + math.sin(ang) * spd * age, max(0.02, tipz + 0.02 + (0.5 * age - 1.6 * age * age) * (0.3 + 0.5 * rnd())))


# --------------------------------------------------------------------------- 카메라(설계도의 열쇠 장면을 Python 판과 똑같이 따라간다)
aspect = ctx.width / ctx.height
fov = math.radians(V3.get("fov", 30))
cam = cv.camera(ctx, lens=12.0 / math.tan(fov / 2))
cam.data.sensor_fit = "VERTICAL"
cam.data.sensor_height = 24.0
cam.data.clip_start = 0.1
cam.data.clip_end = 400
cam.data.dof.use_dof = os.environ.get("CV_PLATE_DOF", "1") != "0"  # 초점이 맞은 설비 앞뒤를 살짝 흐린다
cam.data.dof.aperture_fstop = float(os.environ.get("CV_PLATE_FSTOP", 2.8 if CYC else 1.4))
KEYS = V3["camera"]


def camera_at(t):
    if t <= KEYS[0]["t"]:
        return KEYS[0]
    for k0, k1 in zip(KEYS, KEYS[1:]):
        if k0["t"] <= t < k1["t"]:
            u = (t - k0["t"]) / (k1["t"] - k0["t"]) if k1["t"] > k0["t"] else 1.0
            u = u * u * (3 - 2 * u)
            return dict(target=[lerp(a, b, u) for a, b in zip(k0["target"], k1["target"])], az=lerp(k0["az"], k1["az"], u), el=lerp(k0["el"], k1["el"], u),
                        radius=lerp(k0["radius"], k1["radius"], u), center=[lerp(a, b, u) for a, b in zip(k0["center"], k1["center"])])
    return KEYS[-1]


def alpha_at(t):
    ks = V3["alpha"]
    if not ks or t <= ks[0][0]:
        return ks[0][1] if ks else 0.0
    for (t0, v0), (t1, v1) in zip(ks, ks[1:]):
        if t0 <= t < t1:
            return lerp(v0, v1, (t - t0) / (t1 - t0)) if t1 > t0 else v1
    return ks[-1][1]


def pose(t):
    """t초의 카메라와 움직이는 묶음의 자리를 잡는다."""
    c = camera_at(t)
    tx, ty, tz = c["target"]
    ce = math.cos(c["el"])
    pos = (tx + c["radius"] * math.sin(c["az"]) * ce, ty + c["radius"] * math.sin(c["el"]), tz + c["radius"] * math.cos(c["az"]) * ce)
    cam.location = B(pos)
    look = Vector(B(c["target"])) - Vector(B(pos))
    cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
    cam.data.shift_x = (0.5 - c["center"][0]) * aspect  # 화면 중심을 옮긴다(설명 판을 피해 모형을 한쪽에 둘 때)
    cam.data.shift_y = c["center"][1] - 0.5
    cam.data.dof.focus_distance = c["radius"]
    for node, g in animated:
        px, py, pz = g["pivot"]
        a, kind, hidden = 0.0, g["anim"], False
        if kind == "convey":
            px = g["x_from"] + (g["phase"] + g["speed"] * t) % (g["x_to"] - g["x_from"])
        elif kind == "sway":
            a = g.get("yaw0", 0.0) + g["amp"] * math.sin(t * g["speed"] + g.get("phase", 0.0))
        elif kind == "spin":
            a = t * g["speed"]
        elif kind == "slide":
            k = g["amp"] * (0.5 + 0.5 * math.sin(t * g["speed"]))
            px, py, pz = px + g["axis"][0] * k, py + g["axis"][1] * k, pz + g["axis"][2] * k
        elif kind == "blink":
            hidden = (t * g["speed"]) % 1.0 > g.get("duty", 0.5)
        elif kind == "fill":
            hidden = g["order"] >= (t % g["period"]) / g["period"] * (g["count"] + g.get("keep", 2))
        node.location = B((px, py - (60.0 if hidden else 0.0), pz))
        node.rotation_euler = (0, 0, a)
    pose_robots(t, int(round(t * ctx.fps)))


def on_frame(sc, *_):
    pose((sc.frame_current - 1) / ctx.fps)


bpy.app.handlers.frame_change_pre.append(on_frame)

# --------------------------------------------------------------------------- 렌더
engine = ctx.engine
if engine == "auto":
    engine = "eevee" if cv._has_gpu_for_eevee() else "cycles"
ctx.samples_given = bool(ctx.samples)
if not ctx.samples:
    ctx.samples = int(os.environ.get("CV_PLATE_SAMPLES", 0)) or (24 if engine == "eevee" else 24)
if not int(os.environ.get("CV_PLATE_SAMPLES", 0)) and engine == "cycles" and not ctx.samples_given:
    ctx.samples = 64
used = cv._use_eevee(ctx) if engine == "eevee" else cv._use_cycles(ctx)
if engine == "cycles":  # 실내 조명이 여러 번 되비치도록 반사 횟수를 늘리고, 반짝이는 잡티는 눌러 준다
    cyc = scene.cycles
    cyc.max_bounces = 6
    cyc.diffuse_bounces = 3
    cyc.glossy_bounces = 3
    cyc.transparent_max_bounces = 8
    cyc.sample_clamp_indirect = 4.0
    cyc.adaptive_threshold = 0.03
    cyc.caustics_reflective = False
    cyc.caustics_refractive = False
    try:
        cyc.denoiser = "OPENIMAGEDENOISE"
        cyc.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    except Exception:  # noqa: BLE001
        pass
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - High Contrast"
except Exception:  # noqa: BLE001
    pass
scene.view_settings.exposure = float(os.environ.get("CV_PLATE_EXPOSURE", -0.8 if engine == "cycles" else -0.15))
ee = scene.eevee
for attr, val in (("shadow_pool_size", "1024"), ("shadow_ray_count", 1), ("shadow_step_count", 6), ("use_fast_gi", True), ("fast_gi_distance", 6.0)):
    if hasattr(ee, attr):
        try:
            setattr(ee, attr, val)
        except Exception:  # noqa: BLE001
            pass
settings = scene.render.image_settings
if hasattr(settings, "media_type"):
    settings.media_type = "IMAGE"
settings.file_format = "JPEG"
settings.quality = 93
settings.color_mode = "RGB"
scene.render.use_file_extension = True
os.makedirs(ctx.frames_dir, exist_ok=True)
if sys.platform == "darwin":  # 긴 렌더 도중 컴퓨터가 잠들지 않게 한다(이 렌더가 끝나면 함께 풀린다)
    try:
        import subprocess
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    except Exception:  # noqa: BLE001
        pass

stills = [float(x) for x in os.environ.get("CV_PLATE_STILLS", "").split(",") if x.strip()]
if stills:
    todo = sorted({round(t * ctx.fps) for t in stills})
else:
    todo = [i for i in range(ctx.total) if alpha_at(i / ctx.fps) > 0.02]
    span = os.environ.get("CV_FRAMES", "")
    if span:
        a_, _, b_ = span.partition(":")
        todo = [i for i in todo if int(a_ or 0) <= i < int(b_ or ctx.total)]
todo = [i for i in todo if stills or not os.path.exists(os.path.join(ctx.frames_dir, f"plate_{i:05d}.jpg"))]
print(f"[cv] 실사풍 배경판  Blender {bpy.app.version_string}  엔진 {used}  {ctx.width}x{ctx.height}  {len(todo)}프레임", flush=True)
t0 = time.time()
for n, i in enumerate(todo):
    scene.frame_set(i + 1)
    pose(i / ctx.fps)
    scene.render.filepath = os.path.join(ctx.frames_dir, f"plate_{i:05d}")
    bpy.ops.render.render(write_still=True)
    if n % 24 == 0 or n == len(todo) - 1:
        el = time.time() - t0
        print(f"[cv] {n + 1}/{len(todo)}  {el:.0f}초 경과  남은 시간 약 {el / (n + 1) * (len(todo) - n - 1):.0f}초", flush=True)
print(f"[cv] 배경판 {len(todo)}장, {time.time() - t0:.1f}초", flush=True)
