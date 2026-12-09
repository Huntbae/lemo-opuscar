"""홍보영상 틀 (Blender) — 설계도(promo.spec.json)를 빛과 그림자가 있는 3D 렌더로 재생한다.

배경은 자동화 라인의 3D 모형(피더 → 컨베이어 → 비전 검사 → 협동로봇 적재)이고 카메라가 천천히 돈다.
글자·카드·숫자는 카메라 바로 앞에 붙인 판(HUD)으로 만들어 항상 화면에 고정된다.
현장 영상은 여기서 그리지 않는다. 영상 창의 틀만 그리고, 실제 영상은 cv promo가 나중에 그 자리에 얹는다.
설계도 좌표 (x, y, z)는 Blender 좌표 (x, -z, y)로 옮긴다.

    cv promo 내용.json --only blender          (한 장만: cv still blender promo --t 8 --duration <길이>)
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cvblender as cv  # noqa: E402

import bpy  # noqa: E402

ctx = cv.begin()
spec_path = os.environ.get("CV_PROMO_SPEC") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "promo.spec.json")
with open(spec_path, encoding="utf8") as fh:
    S = json.load(fh)
L3, CAM, COL = S["line3d"], S["line3d"]["camera"], S["colors"]
DUR = S["duration"]
FONT, FONT_BOLD = cv.load_font(ctx), cv.load_font(ctx, bold=True)


def B(p):
    return (p[0], -p[2], p[1])


def clamp01(u):
    return max(0.0, min(1.0, u))


def out_cubic(u):
    return 1 - (1 - u) ** 3


def out_back(u):
    return 1 + 2.70158 * (u - 1) ** 3 + 1.70158 * (u - 1) ** 2


# --------------------------------------------------------------------------- 3D 배경: 라인 모형
cv.sky_world(ctx, "#ffffff", "#dfe6f0", strength=0.55)
cv.sun_light((-7, -9, 13), energy=2.3, angle_deg=6.0)
bpy.ops.mesh.primitive_plane_add(size=300, location=(0, 0, 0))
bpy.context.active_object.data.materials.append(cv.material("Floor", COL["floor"], roughness=1.0))

_mats = {}


def mat(color, emit=0.0):
    key = (color, emit)
    if key not in _mats:
        _mats[key] = cv.material(f"m{len(_mats)}", color, roughness=0.7, emission=emit)
    return _mats[key]


nodes, animated = {"root": None}, []
for g in L3["groups"]:
    node = cv.empty("grp_" + g["name"], B(g["pivot"]))
    nodes[g["name"]] = node
    animated.append((node, g))
for part in L3["parts"]:
    loc = B(part["pos"])
    material = mat(part["color"], part.get("emit", 0.0))
    if part["k"] == "box":
        sx, sy, sz = part["size"]
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        obj = bpy.context.active_object
        obj.scale = (sx, sz, sy)
        obj.rotation_euler = (0, 0, part.get("yaw", 0.0))
    elif part["k"] == "cyl":
        bpy.ops.mesh.primitive_cylinder_add(radius=part["r"], depth=part["h"], vertices=36, location=loc)
        obj = bpy.context.active_object
        if part.get("axis") == "x":
            obj.rotation_euler = (0, math.pi / 2, 0)
        elif part.get("axis") == "z":
            obj.rotation_euler = (math.pi / 2, 0, 0)
        try:
            bpy.ops.object.shade_auto_smooth()
        except Exception:  # noqa: BLE001
            pass
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=part["r"], location=loc, segments=28, ring_count=16)
        obj = bpy.context.active_object
        obj.scale = (1, 1, part.get("squash", 1.0))
        for p in obj.data.polygons:
            p.use_smooth = True
    obj.data.materials.append(material)
    parent = nodes[part.get("g", "root")]
    if parent is not None:
        obj.parent = parent

aspect = ctx.width / ctx.height
fov = math.radians(CAM["fov"])
cam = cv.camera(ctx, lens=18.0 / (aspect * math.tan(fov / 2)))
cam.data.sensor_fit = "HORIZONTAL"
cam.data.clip_start = 0.05

# --------------------------------------------------------------------------- 화면 고정 판(HUD)
D = 1.0  # 카메라에서 판까지의 거리
HUD_H = 2 * D * math.tan(fov / 2)
HUD_W = HUD_H * aspect
W720 = 720 * aspect

_emit = {}


def flat(color):
    """조명과 무관하게 지정한 색 그대로 보이는 재질(글자·카드용)."""
    color = color[:7]
    if color not in _emit:
        m = bpy.data.materials.new("hud" + color)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = cv.srgb(color)
        em.inputs["Strength"].default_value = 1.0
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        _emit[color] = m
    return _emit[color]


def hud_object(obj, depth_index):
    """판 위 물체 공통 설정: 카메라에 붙이고, 그림자를 만들지 않게 한다. 번호가 클수록 앞에 온다."""
    obj.parent = cam
    obj.visible_shadow = False
    for attr in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter"):
        if hasattr(obj, attr):
            setattr(obj, attr, False)
    obj["cv_k"] = (D - depth_index * 0.0006) / D  # 앞으로 당긴 만큼 줄여 같은 크기로 보이게 한다
    return obj


def hud_pos(obj, x, y, sx=1.0, sy=1.0):
    """화면 비율 좌표(왼쪽 위 원점)에 놓는다."""
    k = obj["cv_k"]
    obj.location = ((x - 0.5) * HUD_W * k, (0.5 - y) * HUD_H * k, -D * k)
    obj.scale = (sx * k, sy * k, k)


def rounded_mesh(name, w, h, radius_px, color, n=5):
    """가로 w, 세로 h(화면 비율)의 둥근 사각형. 원점은 가운데."""
    W, Hh = w * HUD_W, h * HUD_H
    r = max(0.0, min(radius_px / 720 * HUD_H, W / 2, Hh / 2))
    pts = []
    if r <= 1e-6:
        pts = [(-W / 2, -Hh / 2), (W / 2, -Hh / 2), (W / 2, Hh / 2), (-W / 2, Hh / 2)]
    else:
        for cx, cy, a0 in ((W / 2 - r, -Hh / 2 + r, -math.pi / 2), (W / 2 - r, Hh / 2 - r, 0), (-W / 2 + r, Hh / 2 - r, math.pi / 2), (-W / 2 + r, -Hh / 2 + r, math.pi)):
            pts += [(cx + r * math.cos(a0 + math.pi / 2 * i / n), cy + r * math.sin(a0 + math.pi / 2 * i / n)) for i in range(n + 1)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(px, py, 0) for px, py in pts], [], [tuple(range(len(pts)))])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(flat(color))
    return obj


def font_scale(font_data, expected):
    """Blender의 글자 크기 1이 실제로 얼마나 큰지 재서, 설계도의 픽셀 크기와 맞추는 배율을 구한다."""
    c = bpy.data.curves.new("probe", "FONT")
    c.body, c.font, c.size = S["font_ref"]["text"], font_data, 1.0
    o = bpy.data.objects.new("probe", c)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    w = o.dimensions.x
    bpy.data.objects.remove(o)
    return expected / w if w > 1e-6 else 1.0


FS = {False: font_scale(FONT, S["font_ref"]["r"]), True: font_scale(FONT_BOLD, S["font_ref"]["b"])}


def text_object(name, body, size_px, color, bold, align):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = body
    curve.font = FONT_BOLD if bold else FONT
    curve.size = size_px / 720 * HUD_H * FS[bold]
    curve.align_x = {"l": "LEFT", "c": "CENTER", "r": "RIGHT"}[align]
    curve.align_y = "CENTER"
    obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(obj)
    curve.materials.append(flat(color))
    return obj


def fmt(e, t):
    v = e["from"] + (e["to"] - e["from"]) * out_cubic(clamp01((t - e["t0"]) / e["count_dur"]))
    return f'{e["prefix"]}{v:,.{e["decimals"]}f}{e["suffix"]}'


items, counters = [], []  # (요소, 물체들)
depth = 0
for i, e in enumerate(S["elements"]):
    kind = e["type"]
    objs = []
    if kind == "text":
        if e["text"]:
            objs.append(("main", hud_object(text_object(f"t{i}", e["text"], e["size"], e["color"], e["weight"] == "b", e["align"]), depth + 1)))
    elif kind == "counter":
        o = hud_object(text_object(f"c{i}", fmt(e, e["t1"]), e["size"], e["color"], True, e["align"]), depth + 1)
        objs.append(("main", o))
        counters.append((e, o))
    elif kind in ("rect", "bar"):
        if e.get("stroke"):  # 테두리: 살짝 큰 판을 뒤에 깐다
            px = 2.5 / W720
            objs.append(("stroke", hud_object(rounded_mesh(f"s{i}", e["w"] + 2 * px, e["h"] + 2 * px * aspect, e.get("radius", 0) + 2.5, e["stroke"]), depth)))
        objs.append(("main", hud_object(rounded_mesh(f"r{i}", e["w"], e["h"], e.get("radius", 0), e["color"]), depth + 1)))
    elif kind == "window":
        pad = 8 / W720
        objs.append(("frame", hud_object(rounded_mesh(f"wf{i}", e["w"] + 2 * pad, e["h"] + 2 * pad * aspect, 14, "#FFFFFF"), depth)))
        objs.append(("main", hud_object(rounded_mesh(f"w{i}", e["w"], e["h"], 0, "#20242C"), depth + 1)))
    depth += 2
    if objs:
        items.append((e, objs))


def place(e, objs, t):
    """시각 t에서 요소의 위치·크기를 정한다. 보이지 않을 때는 크기를 0으로 한다."""
    visible = e["t0"] <= t < e["t1"]
    pin = clamp01((t - e["t0"]) / e["in_dur"])
    eased = out_cubic(pin)
    appear = out_cubic(clamp01(pin * 1.6))  # 투명도 대신 살짝 커지며 나타난다
    dx = -(1 - eased) * 0.03 if e["anim"] == "left" else 0.0
    dy = (1 - eased) * 0.035 if e["anim"] == "up" else 0.0
    s = max(0.0, out_back(pin)) if e["anim"] == "pop" else 0.9 + 0.1 * appear
    if not visible:
        s = 0.0
    for role, o in objs:
        if e["type"] in ("text", "counter"):
            hud_pos(o, e["x"] + dx, e["y"] + dy, s, s)
        elif e["type"] == "bar":
            g = eased if visible else 0.0
            hud_pos(o, e["x"] + e["w"] * g / 2, e["y"] + e["h"] / 2, g, 1.0 if visible else 0.0)
        else:
            hud_pos(o, e["x"] + e["w"] / 2 + dx, e["y"] + e["h"] / 2 + dy, s, s)
        o.keyframe_insert("location", frame=CUR[0])
        o.keyframe_insert("scale", frame=CUR[0])


CUR = [1]
fps = ctx.fps
total = ctx.total
for e, objs in items:
    # 값이 바뀌는 구간에만 키프레임을 찍는다: 나타나기 직전 ~ 등장 끝, 그리고 사라지는 순간
    f_in0 = max(1, int(math.floor(e["t0"] * fps)) + 1)
    f_in1 = min(total, int(math.ceil((e["t0"] + max(e["in_dur"], 0.1)) * fps)) + 2)
    f_out = int(math.ceil(e["t1"] * fps)) + 1
    frames = set(range(max(1, f_in0 - 1), f_in1 + 1)) | {max(1, f_out - 1), f_out}
    if e["t0"] > 0:
        frames.add(1)
    for f in sorted(x for x in frames if 1 <= x <= total):
        CUR[0] = f
        place(e, objs, cv.time_of(ctx, f))

# 숫자 세기: 프레임이 바뀔 때마다 글자를 고쳐 쓴다
def on_frame(scene, *_):
    t = (scene.frame_current - 1) / fps
    for e, o in counters:
        o.data.body = fmt(e, t)


bpy.app.handlers.frame_change_pre.append(on_frame)

# --------------------------------------------------------------------------- 라인 모형과 카메라의 움직임
target = CAM["target"]
for f in range(1, total + 1):
    t = cv.time_of(ctx, f)
    for node, g in animated:
        if g["anim"] == "convey":
            node.location.x = g["x_from"] + (g["phase"] + g["speed"] * t) % (g["x_to"] - g["x_from"])
            node.keyframe_insert("location", frame=f)
        elif g["anim"] in ("sway", "spin"):  # 그 밖의 움직임(깜빡임 등)은 이 엔진에서는 멈춘 채로 둔다
            a = g.get("yaw0", 0.0) + g["amp"] * math.sin(t * g["speed"] + g["phase"]) if g["anim"] == "sway" else t * g["speed"]
            node.rotation_euler = (0, 0, a)
            node.keyframe_insert("rotation_euler", frame=f)
    a = CAM["sweep"][0] + (CAM["sweep"][1] - CAM["sweep"][0]) * (t / DUR)
    cam.location = B([target[0] + math.sin(a) * CAM["radius"], CAM["height"], target[2] + math.cos(a) * CAM["radius"]])
    cv.look_at(cam, B(target))
    cv.key(cam, f, "location", "rotation_quaternion")

cv.render(ctx)
