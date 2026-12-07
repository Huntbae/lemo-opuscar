"""샘플 장면 — 종이비행기 (Blender)

네 엔진이 같은 장면을 그린다. Blender 판의 특징은 실제 빛 계산이다: 부드러운 그림자,
하늘빛이 감도는 음영, 렌즈 카메라의 움직임. 대신 렌더 시간이 가장 길다.

    cv render blender paper_plane --draft
    cv render blender paper_plane --engine cycles --samples 128
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cvblender as cv  # noqa: E402

import bpy  # noqa: E402
from mathutils import Quaternion, Vector  # noqa: E402

ctx = cv.begin()
P = cv.PALETTE
d = ctx.duration


def smooth(u):
    return u * u * (3 - 2 * u)


def clamp01(u):
    return max(0.0, min(1.0, u))


def ground_height(x, y):
    """Three.js 판과 같은 언덕 모양. (Blender는 Z가 위, Y가 화면 안쪽)"""
    z = -y
    return 1.6 * math.sin(x * 0.16 + 0.6) * math.cos(z * 0.13) + 1.1 * math.sin(z * 0.21 + x * 0.05 + 2.4)


def bezier(p0, p1, p2, p3, u):
    v = 1 - u
    return p0 * v**3 + p1 * (3 * v * v * u) + p2 * (3 * v * u * u) + p3 * u**3


def bezier_tangent(p0, p1, p2, p3, u):
    v = 1 - u
    return ((p1 - p0) * (3 * v * v) + (p2 - p1) * (6 * v * u) + (p3 - p2) * (3 * u * u)).normalized()


# ---- 하늘과 빛
cv.sky_world(ctx, P["sky_top"], P["sky_bottom"], strength=0.75)
cv.sun_light((-14, -10, 22), energy=3.0, angle_deg=4.0)
cv.uv_sphere("SunDisc", 3.2, (-34, 60, 26), cv.material("SunDisc", P["sun"], emission=1.3))

# ---- 언덕: 격자를 올록볼록하게 올리고 높이에 따라 색을 섞는다
NX, NY, SX, SY = 110, 80, 220.0, 160.0
verts, faces, heights = [], [], []
for j in range(NY + 1):
    for i in range(NX + 1):
        x = (i / NX - 0.5) * SX
        y = (j / NY - 0.5) * SY
        h = ground_height(x, y)
        verts.append((x, y, h))
        heights.append(h)
for j in range(NY):
    for i in range(NX):
        a = j * (NX + 1) + i
        faces.append((a, a + 1, a + NX + 2, a + NX + 1))
ground = cv.mesh_object("Ground", verts, faces, cv.material("Grass", P["hill_near"], roughness=1.0, attribute="Col"), smooth=True)
col = ground.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
near, far = cv.srgb(P["hill_near"]), cv.srgb(P["hill_far"])
for i, h in enumerate(heights):
    u = clamp01((h + 2.2) / 4.4)
    col.data[i].color = tuple(near[k] + (far[k] - near[k]) * u for k in range(3)) + (1.0,)

# ---- 오솔길: 지형을 따라가는 굵은 곡선
curve = bpy.data.curves.new("Road", "CURVE")
curve.dimensions = "3D"
curve.bevel_depth = 0.55
curve.bevel_resolution = 3
sp = curve.splines.new("NURBS")
pts = []
for i in range(6):
    z3 = 16 - i * 7
    x = 2.2 * math.sin(i * 1.3)
    pts.append((x, -z3, ground_height(x, -z3) + 0.03))
sp.points.add(len(pts) - 1)
for p, co in zip(sp.points, pts):
    p.co = (*co, 1.0)
sp.use_endpoint_u = True
road = bpy.data.objects.new("Road", curve)
bpy.context.scene.collection.objects.link(road)
road.scale = (1, 1, 0.18)
curve.materials.append(cv.material("Road", P["path"], roughness=1.0))

# ---- 구름: 구 여러 개를 뭉친 덩어리가 천천히 흐른다
cloud_mat = cv.material("Cloud", P["cloud"], roughness=1.0, emission=0.25)
for n, (x, y3, z3, s) in enumerate([(-13, 11.5, -16, 1.0), (4, 14, -24, 1.35), (17, 8.5, -12, 0.8)]):
    root = cv.empty(f"Cloud{n}", (x, -z3, y3))
    for k, (cx, cy, cz, r) in enumerate([(-1.5, 0, 0, 1.1), (0, 0.55, 0, 1.55), (1.6, 0.05, 0.2, 1.15), (0.4, 0.1, 0.9, 1.0), (-0.5, 0.15, -0.8, 1.0)]):
        cv.uv_sphere(f"Cloud{n}_{k}", r, (cx, -cz, cy), cloud_mat, parent=root)
    root.scale = (s * 1.25, s * 1.1, s)
    cv.key(root, 1, "location")
    root.location.x = x + (0.35 + n * 0.08) * d
    cv.key(root, ctx.total, "location")

# ---- 종이비행기 (코가 +Y를 향하게 만든 뒤 진행 방향으로 돌린다)
plane_mat = cv.material("Paper", P["plane"], roughness=0.9, emission=0.45)
shade_mat = cv.material("PaperShade", P["plane_shade"], roughness=0.9, emission=0.35)
nose, tail_l, tail_r, spine, keel = (0, 1.5, 0), (-0.95, -1.3, 0.18), (0.95, -1.3, 0.18), (0, -1.1, 0.18), (0, -1.0, -0.5)
plane = cv.mesh_object("PaperPlane", [nose, tail_l, tail_r, spine, keel], [(0, 1, 3), (0, 3, 2), (0, 3, 4)], plane_mat)
plane.data.materials.append(shade_mat)
plane.data.polygons[2].material_index = 1
plane.rotation_mode = "QUATERNION"

F = [Vector(v) for v in ((-17, -6, 3.2), (-7, -10, -2.5), (-1, 4, 15), (15, 10, 10.5))]  # 비행 경로(3차 베지어)

# ---- 점선 궤적: 비행기가 지나간 자리에만 나타난다
trail_mat = cv.material("Trail", P["trail"], roughness=0.6, emission=0.6)
DASHES = 46
dashes = []
for i in range(DASHES):
    du = (i + 0.5) / DASHES
    bpy.ops.mesh.primitive_cylinder_add(radius=0.075, depth=0.5, vertices=10, location=bezier(*F, du))
    dash = bpy.context.active_object
    dash.name = f"Dash{i:02d}"
    dash.data.materials.append(trail_mat)
    dash.rotation_mode = "QUATERNION"
    dash.rotation_quaternion = bezier_tangent(*F, du).to_track_quat("Z", "Y")
    dash.scale = (0, 0, 0)
    dashes.append((du, dash, False))

cam = cv.camera(ctx, lens=30)

# ---- 프레임마다 위치를 계산해 키프레임으로 찍는다(네 엔진이 같은 수식을 쓴다)
for f in range(1, ctx.total + 1):
    t = cv.time_of(ctx, f)
    u = smooth(clamp01((t - 0.4) / (d - 0.8)))

    p = bezier(*F, u)
    tan = bezier_tangent(*F, clamp01(max(0.001, min(0.999, u))))
    plane.location = p + Vector((0, 0, 0.12 * math.sin(t * 6)))
    q = tan.to_track_quat("Y", "Z")
    roll = 0.35 * math.sin(t * 1.7) - tan.x * 0.25
    plane.rotation_quaternion = q @ Quaternion((0, 1, 0), roll)  # 진행 방향 + 살짝 기울기
    appear = clamp01(t / 0.4)
    s = 1.9 * (1 - (1 - appear) ** 3)
    plane.scale = (s, s, s)
    cv.key(plane, f, "location", "rotation_quaternion", "scale")

    for idx, (du, dash, shown) in enumerate(dashes):
        if not shown and du < u - 0.03:
            dash.scale = (0, 0, 0)
            cv.key(dash, f - 1, "scale")
            dash.scale = (1, 1, 1)
            cv.key(dash, f, "scale")
            dashes[idx] = (du, dash, True)

    a = -0.28 + 0.34 * (t / d)
    cam.location = (math.sin(a) * 31, -math.cos(a) * 31, 6.2 + 1.6 * (t / d))
    cv.look_at(cam, (-1 + p.x * 0.18, 4, 5.6 + p.z * 0.12), up="Y")
    cv.key(cam, f, "location", "rotation_quaternion")

cv.render(ctx)
