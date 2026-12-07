"""cvblender — Blender 장면 스크립트 공용 도구 (Blender 4.2 LTS 이상, 5.x 확인).

장면 스크립트는 이렇게 시작한다.

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import cvblender as cv

    ctx = cv.begin()          # 빈 장면 + 해상도·fps·길이 설정
    ...                       # 물체·재질·키프레임 만들기
    cv.render(ctx)            # PNG 프레임 출력 (MP4 묶기는 cv 명령이 한다)

실행은 `cv render blender <장면>` 이 대신 해 준다:
    blender --background --factory-startup --python scenes/<장면>.py -- --frames-dir <폴더>
"""
import argparse
import math
import os
import sys
import time

import bpy
from mathutils import Vector

PALETTE = {
    "sky_top": "#4f9be8", "sky_bottom": "#d6ecfa", "cloud": "#ffffff", "hill_far": "#8fcf7a", "hill_near": "#57a84e",
    "path": "#e9d9a6", "plane": "#ffffff", "plane_shade": "#d9dee6", "trail": "#f6c945", "sun": "#ffe38a",
}


def srgb(hex_color, alpha=1.0):
    """#rrggbb → Blender가 쓰는 선형 RGBA."""
    h = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, alpha)


class Ctx:
    pass


def begin():
    """명령줄·환경 변수를 읽고 빈 장면을 준비한다."""
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", default=os.path.join(os.getcwd(), "frames"))
    ap.add_argument("--engine", default=os.environ.get("CV_BLENDER_ENGINE", "auto"), choices=["auto", "eevee", "cycles"])
    ap.add_argument("--samples", type=int, default=0)
    ap.add_argument("--still", type=int, default=0, help="이 프레임 한 장만 렌더")
    args = ap.parse_args(argv)

    env = os.environ
    ctx = Ctx()
    ctx.width = int(env.get("CV_WIDTH", 1280))
    ctx.height = int(env.get("CV_HEIGHT", 720))
    ctx.fps = int(env.get("CV_FPS", 30))
    ctx.duration = float(env.get("CV_DURATION", 5))
    ctx.quality = env.get("CV_QUALITY", "final")
    ctx.font_path = env.get("CV_FONT_PATH", "")
    ctx.font_bold_path = env.get("CV_FONT_BOLD_PATH", "")
    ctx.frames_dir = args.frames_dir
    ctx.engine = args.engine
    ctx.samples = args.samples
    ctx.still = args.still
    ctx.total = max(1, round(ctx.duration * ctx.fps))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    ctx.scene = scene
    scene.render.resolution_x = ctx.width
    scene.render.resolution_y = ctx.height
    scene.render.resolution_percentage = 100
    scene.render.fps = ctx.fps
    scene.frame_start = 1
    scene.frame_end = ctx.total
    # 밝고 선명한 색을 그대로 내기 위해 Standard 변환을 쓴다(영화 톤을 원하면 'AgX'로 바꾼다).
    scene.view_settings.view_transform = "Standard"
    # 새 키프레임은 직선 보간(등속)으로 찍는다. 가감속은 수식으로 직접 계산해 넣는다.
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    return ctx


def time_of(ctx, frame):
    """프레임 번호(1부터) → 초."""
    return (frame - 1) / ctx.fps


# --------------------------------------------------------------------------- 재질·물체
def material(name, color, roughness=0.8, emission=0.0, attribute=None):
    """Principled BSDF 단색 재질. attribute를 주면 그 색 속성(정점 색)을 바탕색으로 쓴다."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = srgb(color)
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        bsdf.inputs["Emission Color"].default_value = srgb(color)
        bsdf.inputs["Emission Strength"].default_value = emission
    if attribute:
        node = nt.nodes.new("ShaderNodeAttribute")
        node.attribute_name = attribute
        nt.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def mesh_object(name, verts, faces, mat=None, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if mat:
        mesh.materials.append(mat)
    return obj


def uv_sphere(name, radius, location, mat=None, segments=24, rings=14, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=location, segments=segments, ring_count=rings)
    obj = bpy.context.active_object
    obj.name = name
    for p in obj.data.polygons:
        p.use_smooth = True
    if mat:
        obj.data.materials.append(mat)
    if parent:
        obj.parent = parent
    return obj


def empty(name, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    return obj


def sky_world(ctx, top, bottom, strength=1.0):
    """위아래 색이 다른 하늘 배경(조명 겸용)."""
    world = ctx.scene.world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = -0.1
    ramp.inputs["From Max"].default_value = 0.45
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = srgb(bottom)
    mix.inputs["B"].default_value = srgb(top)
    # 화면에 보이는 하늘은 원래 밝기로, 물체를 비추는 환경광만 strength로 조절한다.
    bg_light = nt.nodes.new("ShaderNodeBackground")
    bg_light.inputs["Strength"].default_value = strength
    bg_view = nt.nodes.new("ShaderNodeBackground")
    bg_view.inputs["Strength"].default_value = 1.0
    path = nt.nodes.new("ShaderNodeLightPath")
    pick = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Value"])
    nt.links.new(ramp.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bg_light.inputs["Color"])
    nt.links.new(mix.outputs["Result"], bg_view.inputs["Color"])
    nt.links.new(path.outputs["Is Camera Ray"], pick.inputs["Fac"])
    nt.links.new(bg_light.outputs["Background"], pick.inputs[1])
    nt.links.new(bg_view.outputs["Background"], pick.inputs[2])
    nt.links.new(pick.outputs["Shader"], out.inputs["Surface"])


def sun_light(direction_from, energy=4.0, color="#fff3cf", angle_deg=3.0):
    """direction_from 위치에서 원점을 비추는 태양광."""
    data = bpy.data.lights.new("Sun", "SUN")
    data.energy = energy
    data.color = srgb(color)[:3]
    data.angle = math.radians(angle_deg)  # 클수록 그림자 가장자리가 부드럽다
    obj = bpy.data.objects.new("Sun", data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = direction_from
    look_at(obj, (0, 0, 0))
    return obj


def camera(ctx, lens=35.0):
    data = bpy.data.cameras.new("Camera")
    data.lens = lens
    data.clip_end = 1000
    obj = bpy.data.objects.new("Camera", data)
    bpy.context.scene.collection.objects.link(obj)
    ctx.scene.camera = obj
    return obj


def look_at(obj, target, up="Y"):
    """obj의 -Z축(카메라·조명이 보는 방향)이 target을 향하게 돌린다."""
    d = Vector(target) - Vector(obj.location)
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = d.to_track_quat("-Z", up)


def key(obj, frame, *paths):
    """지금 값을 키프레임으로 찍는다. 예: key(plane, f, 'location', 'rotation_quaternion')"""
    for p in paths:
        obj.keyframe_insert(data_path=p, frame=frame)


def load_font(ctx, bold=False):
    """`cv font`로 지정한 글꼴을 불러온다. 없으면 멈춘다(임의 대체 금지). bold는 굵은 글꼴 파일.
    사용 예: text_obj.data.font = cv.load_font(ctx)"""
    if not ctx.font_path or not os.path.exists(ctx.font_path):
        raise SystemExit("글꼴이 지정되지 않았습니다. `cv font <ttf/otf 경로>`로 지정한 뒤 다시 렌더하십시오.")
    path = ctx.font_bold_path if (bold and ctx.font_bold_path and os.path.exists(ctx.font_bold_path)) else ctx.font_path
    return bpy.data.fonts.load(path, check_existing=True)


# --------------------------------------------------------------------------- 렌더
def _engine_ids():
    return {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}


def _use_eevee(ctx):
    scene = ctx.scene
    for ident in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):  # 4.2~4.5는 _NEXT, 5.x는 다시 BLENDER_EEVEE
        try:
            scene.render.engine = ident
            break
        except TypeError:
            continue
    samples = ctx.samples or (16 if ctx.quality == "draft" else 64)
    ee = scene.eevee
    for attr, val in (("taa_render_samples", samples), ("use_shadows", True), ("use_raytracing", ctx.quality != "draft"), ("use_gtao", True)):
        if hasattr(ee, attr):
            try:
                setattr(ee, attr, val)
            except Exception:
                pass
    return scene.render.engine


def _use_cycles(ctx):
    scene = ctx.scene
    scene.render.engine = "CYCLES"
    cy = scene.cycles
    cy.samples = ctx.samples or (12 if ctx.quality == "draft" else 96)
    cy.use_denoising = True
    cy.use_adaptive_sampling = True
    cy.max_bounces = 4
    scene.render.use_persistent_data = True  # 프레임마다 장면을 다시 올리지 않아 애니메이션 렌더가 빨라진다
    device = os.environ.get("CV_CYCLES_DEVICE", "auto").upper()
    if device != "CPU":
        # GPU가 있으면 쓴다(애플 실리콘은 METAL). 없으면 조용히 CPU로 남는다.
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for kind in (["METAL"] if sys.platform == "darwin" else ["OPTIX", "CUDA", "HIP", "ONEAPI"]):
                try:
                    prefs.compute_device_type = kind
                except TypeError:
                    continue
                prefs.get_devices()
                gpus = [d for d in prefs.devices if d.type == kind]
                if gpus:
                    for d in prefs.devices:
                        d.use = d.type == kind
                    cy.device = "GPU"
                    print(f"[cv] Cycles 장치: {kind} ({gpus[0].name})")
                    break
        except Exception as e:  # noqa: BLE001
            print(f"[cv] GPU 설정을 건너뜀: {e}")
    return "CYCLES"


def _has_gpu_for_eevee():
    """EEVEE는 GPU(또는 화면 장치)가 필요하다. 화면 없는 리눅스 서버에서는 Cycles로 돌린다."""
    if sys.platform in ("darwin", "win32"):
        return True
    if os.environ.get("CV_FORCE_EEVEE"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and os.path.exists("/dev/dri")


def render(ctx):
    scene = ctx.scene
    engine = ctx.engine
    if engine == "auto":
        engine = "eevee" if _has_gpu_for_eevee() else "cycles"
    used = _use_eevee(ctx) if engine == "eevee" else _use_cycles(ctx)

    settings = scene.render.image_settings
    if hasattr(settings, "media_type"):  # Blender 5.x
        settings.media_type = "IMAGE"
    settings.file_format = "PNG"
    settings.color_mode = "RGB"
    scene.render.film_transparent = False
    os.makedirs(ctx.frames_dir, exist_ok=True)
    scene.render.use_file_extension = True

    print(f"[cv] Blender {bpy.app.version_string}  엔진 {used}  {ctx.width}x{ctx.height} @{ctx.fps}fps  {ctx.total}프레임  품질 {ctx.quality}", flush=True)
    t0 = time.time()
    if ctx.still:
        scene.frame_set(ctx.still)
        scene.render.filepath = os.path.join(ctx.frames_dir, f"{ctx.still:04d}")
        bpy.ops.render.render(write_still=True)
    else:
        scene.render.filepath = os.path.join(ctx.frames_dir, "")
        bpy.ops.render.render(animation=True)
    done = [f for f in os.listdir(ctx.frames_dir) if f.endswith(".png")]
    print(f"[cv] 프레임 {len(done)}장, {time.time() - t0:.1f}초", flush=True)
    if not done:
        raise SystemExit("프레임이 한 장도 만들어지지 않았습니다.")
