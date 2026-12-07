"""새 장면 틀 (Blender) — `cv new blender <이름>` 으로 복사된다.

좌표계: Z가 위, -Y가 카메라 쪽(앞). 시간은 프레임(1부터)이며 cv.time_of(ctx, f)로 초를 얻는다.
    cv still blender <이름> --t 1.0        한 장만 먼저 확인(빠름)
    cv render blender <이름> --draft
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cvblender as cv  # noqa: E402

import bpy  # noqa: E402

ctx = cv.begin()
P = cv.PALETTE

cv.sky_world(ctx, P["sky_top"], P["sky_bottom"], strength=0.8)
cv.sun_light((-6, -8, 12), energy=3.0, angle_deg=4.0)

# 바닥과 상자
bpy.ops.mesh.primitive_plane_add(size=40)
bpy.context.active_object.data.materials.append(cv.material("Floor", P["hill_far"], roughness=1.0))
bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))
box = bpy.context.active_object
box.data.materials.append(cv.material("Box", P["trail"], roughness=0.5))

cam = cv.camera(ctx, lens=35)
cam.location = (7, -9, 5)
cv.look_at(cam, (0, 0, 1))

# 프레임마다 값을 계산해 키프레임으로 찍는다
for f in range(1, ctx.total + 1):
    u = cv.time_of(ctx, f) / ctx.duration  # 0~1 진행률
    box.rotation_euler = (0, 0, u * math.tau)
    box.location.z = 1 + 0.6 * abs(math.sin(u * math.tau))
    cv.key(box, f, "rotation_euler", "location")

# 글자를 쓰려면 `cv font <글꼴 파일>` 지정 후: text.data.font = cv.load_font(ctx)

cv.render(ctx)
