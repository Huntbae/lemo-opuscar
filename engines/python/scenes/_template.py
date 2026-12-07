"""새 장면 틀 (Python) — `cv new python <이름>` 으로 복사된다.

좌표는 0~1 비율(왼쪽 위 원점), 굵기·반지름은 720p 기준 픽셀로 적는다.
    cv render python <이름> --draft
"""
import math

from cvkit import Movie, ease, palette

movie = Movie()  # 해상도·fps·길이·출력 경로는 cv 명령이 넘겨준다

for f in movie.frames():
    t, d = f.t, movie.duration  # t: 지금 시각(초), d: 전체 길이(초)

    f.gradient(palette.sky_top, palette.sky_bottom)

    # 0.3초부터 1.5초 사이에 왼쪽에서 오른쪽으로 선이 그어진다
    u = ease.out_cubic(ease.window(t, 0.3, 1.5))
    f.line([(0.15, 0.5), (0.15 + 0.7 * u, 0.5)], width=6, color=palette.ink, wobble=1.5, salt=1)

    # 공이 통통 튄다
    y = 0.5 - 0.18 * abs(math.sin(t * 3.0))
    f.circle((0.15 + 0.7 * f.u, y - 0.04), 22, palette.trail)

    # 글자를 쓰려면 먼저 `cv font <글꼴 파일>` 로 글꼴을 지정한다.
    # f.text("제목", (0.5, 0.2), size=56)
