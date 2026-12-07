# Python 엔진 — 손그림풍 2D

위치: `engines/python/` · 장면: `engines/python/scenes/<이름>.py` · 도구: `cvkit` (Pillow + numpy)

## 기본 꼴

```python
from cvkit import Movie, ease, palette, bezier, path_points

movie = Movie()                       # 해상도·fps·길이·출력은 cv 명령이 넘긴다
for f in movie.frames():              # 프레임마다 한 번
    t, d = f.t, movie.duration        # t 초, d 전체 길이.  f.u 는 0~1 진행률
    f.gradient(palette.sky_top, palette.sky_bottom)
    f.line([(0.1, 0.5), (0.9, 0.5)], width=6, wobble=1.5, salt=1)
```

`Movie(supersample=2, boil_hold=3, paper=0.05)` — 순서대로 계단 현상 줄이기 배율, 선이 바뀌는 간격(프레임),
종이 질감 세기(0이면 끔).

## 단위

- 좌표: **0~1 비율**, 왼쪽 위가 (0,0). 세로 영상으로 바꿔도 구도가 유지된다.
- 굵기·반지름·글자 크기: **720p 기준 픽셀**. 해상도가 올라가면 자동으로 커진다.

## 그리기 도구 (Frame)

| 메서드 | 용도 |
|---|---|
| `fill(color)` / `gradient(top, bottom)` | 배경 |
| `line(pts, width, color, wobble, salt, closed)` | 손으로 그은 듯 떨리는 선. `wobble=0`이면 반듯한 선 |
| `dashed(pts, ..., upto=0~1)` | 점선. `upto`를 키우면 선이 그려지는 효과 |
| `polygon(pts, fill, wobble)` / `circle(c, r, fill)` | 면 |
| `blob(c, r, fill, lumps, outline)` | 구름·덤불 같은 덩어리 |
| `hatch(pts, color, spacing, angle)` | 다각형 안 연필 빗금 |
| `text(s, at, size, color, anchor)` | 글자 (글꼴 미지정이면 오류) |
| `f.image`, `f.draw` | Pillow 원본 객체. 도구에 없는 것은 직접 그린다 |

`salt`는 선마다 다른 정수를 준다. 같은 값을 쓰면 두 선이 똑같이 떨려 어색하다.

## 움직임

```python
u = ease.out_cubic(ease.window(t, 0.5, 1.8))   # 0.5~1.8초 구간을 0→1로, 감속 곡선
x = 0.2 + 0.6 * u
pos = bezier(p0, p1, p2, p3, u)                # 곡선 위의 점
pts = path_points([p0, p1, p2, p3], 80)        # 곡선을 점 80개로
```

가감속: `ease.linear · in_out · in_cubic · out_cubic · out_elastic`. 모든 값은 `t`에서 계산한다(누적 금지).

## 데이터·수학

- numpy로 계산한 좌표를 0~1로 정규화해 `line`/`polygon`에 넣으면 손그림풍 그래프가 된다.
- matplotlib 그림을 프레임으로 쓰려면 `fig.canvas.buffer_rgba()`를 Pillow 이미지로 바꿔 `f.image.paste(...)`.
  matplotlib 글자도 지정 글꼴만 쓴다: `font_manager.fontManager.addfont(os.environ["CV_FONT_PATH"])`.
- 수식 애니메이션이 중심이면 Manim이 낫다: `cv setup --only python --with-manim` 후 가상환경의
  `engines/python/.venv/bin/manim` 을 직접 실행한다(`cv render` 대상이 아니다). LaTeX 수식은 LaTeX 설치가 따로 필요하다.

## 주의

- 한 프레임에 0.05~0.2초가 든다. 1080p·60fps는 프레임 수가 4배 이상이므로 초안으로 먼저 확인한다.
- `blob`의 모양은 `salt`로 정해진다. 프레임마다 값이 바뀌면 구름이 깜빡인다 — 고정 값을 쓴다.
- 선이 덜덜 떨리는 정도는 `boil_hold`(간격)와 `wobble`(크기)로 조절한다. 차분한 장면은 `boil_hold=6`.
