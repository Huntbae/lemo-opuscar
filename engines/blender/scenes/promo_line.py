"""홍보영상 공정 라인의 실사풍 배경판 — 설계도(promo.spec.json)의 라인 모형을 공장 바닥·조명·금속 재질로 렌더한다.

Python 손그림 판이 3D 모형을 보여 주는 구간(공정 흐름, 공정 따라가기 등)의 배경으로 쓰인다.
카메라는 설계도의 view3d.camera 열쇠 장면을 Python 판과 똑같이 따라가므로, 그 위에 얹는 안내선과 번호표가 설비에 정확히 맞는다.
글자와 판은 여기서 그리지 않는다. 3D가 보이는 프레임만 plate_00000.jpg(0부터 센 프레임 번호)로 저장한다.

    cv promo 내용.json --only python --real3d          (배경판 렌더 → Python 판에 깔기까지 한 번에)

환경 변수: CV_PLATE_STILLS="12.5,80" 이면 그 시각(초)의 장면만 시험 렌더. CV_PLATE_EXPOSURE 로 밝기 조절(기본 0).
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
scene = ctx.scene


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


# --------------------------------------------------------------------------- 공장 환경: 바닥, 안전선, 벽, 조명
cv.sky_world(ctx, "#f3f5f8", "#dfe4ea", strength=float(os.environ.get("CV_PLATE_WORLD", 0.38)))
# 햇빛 대신 높은 창에서 드는 빛(Python 판의 빛 방향과 같게 왼쪽 앞 위에서)
cv.sun_light((-5.0, -6.5, 12.0), energy=float(os.environ.get("CV_PLATE_SUN", 4.6)), color="#fff1dc", angle_deg=2.5)
for lx in (-6.0, 0.0, 6.0):  # 천장 조명
    light = bpy.data.lights.new("Ceiling", "AREA")
    light.shape = "RECTANGLE"
    light.size, light.size_y = 3.2, 1.2
    light.energy = float(os.environ.get("CV_PLATE_AREA", 520))
    light.color = (1.0, 0.98, 0.95)
    lo = bpy.data.objects.new("Ceiling", light)
    lo.location = (lx, 0.5, 6.5)
    scene.collection.objects.link(lo)

floor_mat = pbr("Floor", "#3F7F62", 0.0, 0.32, coat=0.5)  # 초록 에폭시 바닥
nt = floor_mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 1.6
noise.inputs["Detail"].default_value = 6.0
ramp = nt.nodes.new("ShaderNodeMapRange")
ramp.inputs["To Min"].default_value = 0.16
ramp.inputs["To Max"].default_value = 0.38
nt.links.new(noise.outputs["Fac"], ramp.inputs["Value"])
nt.links.new(ramp.outputs["Result"], bsdf.inputs["Roughness"])
bpy.ops.mesh.primitive_plane_add(size=160, location=(0, 0, 0))
bpy.context.active_object.data.materials.append(floor_mat)

FL = V3["floor"]
line_mat = pbr("SafetyLine", "#F2C230", 0.0, 0.5)
x0, x1, z0, z1 = FL["x0"], FL["x1"], FL["z0"], FL["z1"]
for (cx, cz, w, d) in (((x0 + x1) / 2, z1, x1 - x0, 0.1), ((x0 + x1) / 2, z0, x1 - x0, 0.1), (x0, (z0 + z1) / 2, 0.1, z1 - z0), (x1, (z0 + z1) / 2, 0.1, z1 - z0)):
    add_box(B([cx, 0.002, cz]), [w, 0.004, d], line_mat, bevel=0)
walk_mat = pbr("Walkway", "#D9DEE2", 0.0, 0.45, coat=0.2)  # 라인 앞 통로
add_box(B([(x0 + x1) / 2, 0.0015, z1 + 1.6]), [x1 - x0 + 8, 0.003, 2.2], walk_mat, bevel=0)

wall_mat = pbr("Wall", "#D5DADF", 0.0, 0.7)
dado_mat = pbr("Dado", "#8FA3B8", 0.0, 0.6)
col_mat = pbr("Column", "#B8C2CC", 0.0, 0.55)
add_box(B([0, 4.0, -9.0]), [140, 8.0, 0.3], wall_mat, bevel=0)
add_box(B([0, 0.6, -8.83]), [140, 1.2, 0.05], dado_mat, bevel=0)
for cx in range(-48, 49, 8):
    add_box(B([cx + 3.0, 4.0, -8.7]), [0.45, 8.0, 0.45], col_mat)
    bpy.ops.mesh.primitive_plane_add(size=1, location=B([cx - 1.0, 4.6, -8.84]), rotation=(math.pi / 2, 0, 0))  # 높은 창
    win = bpy.context.active_object
    win.scale = (4.2, 1.6, 1)
    win.data.materials.append(pbr(f"Win{cx}", "#EAF4FF", 0.0, 0.2, emission=1.6))

# --------------------------------------------------------------------------- 라인 모형
nodes, animated = {None: None}, []
for g in L3["groups"]:
    node = cv.empty("grp_" + g["name"], B(g["pivot"]))
    nodes[g["name"]] = node
    animated.append((node, g))
for part in L3["parts"]:
    material = mat(part["color"], part.get("emit", 0.0))
    parent = nodes[part.get("g")]
    if part["k"] == "box":
        add_box(B(part["pos"]), part["size"], material, yaw=part.get("yaw", 0.0), parent=parent)
    elif part["k"] == "cyl":
        add_cyl(B(part["pos"]), part["r"], part["h"], material, axis=part.get("axis", "y"), parent=parent)
    else:
        add_sphere(B(part["pos"]), part["r"], material, squash=part.get("squash", 1.0), parent=parent)

# 설계도에 없는 잔손질: 컨베이어 양끝 롤러와 옆 가드, 상자 안쪽
conv = next((p for p in L3["parts"] if p["k"] == "box" and p["color"].upper() == "#3A3F47" and p["size"][0] > 3), None)
if conv:
    cx, cy, cz = conv["pos"]
    half = conv["size"][0] / 2
    steel = mat("#C9CED6")
    for ex in (cx - half - 0.02, cx + half + 0.02):
        add_cyl(B([ex, cy - 0.03, cz]), 0.075, conv["size"][2] + 0.12, steel, axis="z")
    for sz_ in (-1, 1):
        add_box(B([cx, cy + 0.05, cz + sz_ * (conv["size"][2] / 2 + 0.06)]), [conv["size"][0] + 0.1, 0.07, 0.025], steel)
inner = pbr("CrateInside", "#1E2430", 0.3, 0.6)
for part in L3["parts"]:
    if part["k"] == "box" and part["color"].upper() == "#2F6FD6":
        w, h, d = part["size"]
        add_box(B([part["pos"][0], part["pos"][1] + h / 2 - 0.004, part["pos"][2]]), [w - 0.09, 0.012, d - 0.09], inner, yaw=part.get("yaw", 0.0), parent=nodes[part.get("g")], bevel=0)

# --------------------------------------------------------------------------- 카메라(설계도의 열쇠 장면을 Python 판과 똑같이 따라간다)
aspect = ctx.width / ctx.height
fov = math.radians(V3.get("fov", 30))
cam = cv.camera(ctx, lens=12.0 / math.tan(fov / 2))
cam.data.sensor_fit = "VERTICAL"
cam.data.sensor_height = 24.0
cam.data.clip_start = 0.1
cam.data.clip_end = 400
cam.data.dof.use_dof = os.environ.get("CV_PLATE_DOF", "1") != "0"  # 초점이 맞은 설비 앞뒤를 살짝 흐린다
cam.data.dof.aperture_fstop = 1.4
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


def on_frame(sc, *_):
    pose((sc.frame_current - 1) / ctx.fps)


bpy.app.handlers.frame_change_pre.append(on_frame)

# --------------------------------------------------------------------------- 렌더
engine = ctx.engine
if engine == "auto":
    engine = "eevee" if cv._has_gpu_for_eevee() else "cycles"
if not ctx.samples:
    ctx.samples = 24 if engine == "eevee" else 20
used = cv._use_eevee(ctx) if engine == "eevee" else cv._use_cycles(ctx)
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - High Contrast"
except Exception:  # noqa: BLE001
    pass
scene.view_settings.exposure = float(os.environ.get("CV_PLATE_EXPOSURE", -0.15))
settings = scene.render.image_settings
if hasattr(settings, "media_type"):
    settings.media_type = "IMAGE"
settings.file_format = "JPEG"
settings.quality = 93
settings.color_mode = "RGB"
scene.render.use_file_extension = True
os.makedirs(ctx.frames_dir, exist_ok=True)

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
