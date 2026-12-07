# Blender 엔진 — 영화적 3D

위치: `engines/blender/` · 장면: `scenes/<이름>.py` · 도구: `cvblender.py` · Blender 4.2 LTS 이상(5.3에서 확인)

## 기본 꼴

```python
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cvblender as cv
import bpy

ctx = cv.begin()                               # 빈 장면 + 해상도·fps·길이
cv.sky_world(ctx, "#4f9be8", "#d6ecfa", strength=0.8)
cv.sun_light((-6, -8, 12), energy=3.0, angle_deg=4.0)
cam = cv.camera(ctx, lens=35); cam.location = (7, -9, 5); cv.look_at(cam, (0, 0, 1))

for f in range(1, ctx.total + 1):              # 프레임은 1부터
    t = cv.time_of(ctx, f)                     # 초
    obj.location.z = 1 + math.sin(t)
    cv.key(obj, f, "location")                 # 지금 값을 키프레임으로

cv.render(ctx)                                 # PNG 프레임 출력 → cv 명령이 MP4로 묶는다
```

좌표: **Z가 위**, 카메라 기본 방향은 -Z(그래서 `look_at`을 쓴다). Three.js 좌표 (x, y, z) ↔ Blender (x, -z, y).

## cvblender 도구

| 함수 | 용도 |
|---|---|
| `begin()` | 설정을 읽고 빈 장면 준비. `ctx.width/height/fps/duration/total/quality` |
| `material(name, color, roughness, emission, attribute)` | 단색 재질(Principled BSDF) |
| `mesh_object(name, verts, faces, mat, smooth)` | 좌표로 직접 메시 만들기 |
| `uv_sphere(...)`, `empty(...)` | 구, 빈 부모 |
| `sky_world(ctx, top, bottom, strength)` | 위아래 색이 다른 하늘(환경광 겸용) |
| `sun_light(위치, energy, color, angle_deg)` | 태양광. `angle_deg`가 클수록 그림자가 부드럽다 |
| `camera(ctx, lens)`, `look_at(obj, target)` | 카메라와 조준 |
| `key(obj, frame, "location", ...)` | 키프레임 |
| `load_font(ctx)` | 지정 글꼴 불러오기(없으면 중단) |
| `render(ctx)` | 렌더 엔진 선택 + 출력 |

그 밖의 것은 `bpy`를 직접 쓴다(`bpy.ops.mesh.primitive_*_add`, 모디파이어, 곡선 등).

## 렌더 엔진

| 엔진 | 특징 | 언제 |
|---|---|---|
| EEVEE (`--engine eevee`) | GPU 실시간 방식. Cycles보다 훨씬 빠르다 | 맥·윈도우 기본값. 대부분의 작업 |
| Cycles (`--engine cycles`) | 빛을 실제로 추적. 가장 사실적, 가장 느림 | 유리·반사·부드러운 간접광이 중요한 최종본 |

`auto`(기본)는 맥·윈도우에서 EEVEE, 화면 장치가 없는 리눅스 서버에서 Cycles(CPU)를 고른다.
Cycles는 GPU가 있으면 자동으로 쓴다(애플 실리콘은 Metal). `CV_CYCLES_DEVICE=CPU`로 끌 수 있다.

## 시간 줄이기 (가장 느린 엔진이므로 순서를 지킨다)

1. `cv still blender <장면> --t 2 --draft` — 한 장으로 구도·조명·색을 먼저 맞춘다.
2. `cv render blender <장면> --draft` — 해상도 절반·15fps·저샘플로 움직임을 확인한다.
3. 최종은 한 번만: `cv render blender <장면> [--engine cycles --samples 128]`.

참고 수치(Cycles, CPU 2코어, 640x360, 12샘플): 프레임당 약 2.6초. 720p·96샘플은 수십 배가 걸린다.
`--samples`를 절반으로 줄이면 시간도 대략 절반이다. 노이즈 제거는 켜져 있다.

## 글자

```python
bpy.ops.object.text_add(location=(0, 0, 2))
txt = bpy.context.active_object
txt.data.body = "제목"
txt.data.font = cv.load_font(ctx)      # 지정 글꼴만. 없으면 여기서 멈춘다
```

## 주의

- 색 변환은 `Standard`로 맞춰 두었다(선명한 색). 영화 톤을 원하면 `ctx.scene.view_settings.view_transform = "AgX"`.
- 얇은 한 겹 메시(종이 등)는 뒷면에 바닥 색이 비쳐 어둡게 보인다. 재질에 `emission`을 조금 준다.
- Blender 5.x에서 바뀐 API(`image_settings.media_type`, 엔진 이름 `BLENDER_EEVEE`/`_NEXT`)는 `cvblender.render`가 처리한다.
  장면 코드에서 `action.fcurves`에 직접 접근하지 않는다(5.x에서 구조가 바뀌었다). 보간은 기본 직선으로 설정되어 있다.
- `.blend`로 저장해 사람이 열어 보게 하려면 `cv.render(ctx)` 앞에 `bpy.ops.wm.save_as_mainfile(filepath=...)`.
