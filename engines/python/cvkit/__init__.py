"""cvkit — 손그림풍 코드 애니메이션을 위한 작은 도구 모음.

Pillow + numpy 만 쓰므로 맥·윈도우·리눅스 어디서나 추가 시스템 라이브러리 없이 설치된다.

    from cvkit import Movie, palette, ease

    movie = Movie()                      # 해상도·fps·길이·출력 경로는 cv 명령이 환경 변수로 넘긴다
    for frame in movie.frames():         # frame.t = 초, frame.u = 0~1 진행률
        frame.gradient("#4f9be8", "#d6ecfa")
        frame.line([(0.1, 0.5), (0.9, 0.5)], width=6, color="#222")
    movie.close()

좌표는 모두 0~1 비율(가로 x, 세로 y, 왼쪽 위가 원점)로 적는다. 해상도가 바뀌어도 그림이 그대로 맞는다.
"""
from __future__ import annotations

import math
import os
import random
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, Sequence

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

__all__ = ["Movie", "Frame", "ease", "palette", "hex_rgb", "lerp", "bezier", "path_points"]

Point = tuple[float, float]


# --------------------------------------------------------------------------- 색·수학
def hex_rgb(c) -> tuple[int, int, int]:
    if isinstance(c, (tuple, list)):
        return tuple(int(v) for v in c[:3])
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return tuple(int(c[i : i + 2], 16) for i in (0, 2, 4))


def lerp(a, b, u):
    return a + (b - a) * u


class ease:
    """자주 쓰는 가감속 곡선. 입력·출력 모두 0~1."""

    @staticmethod
    def linear(u):
        return u

    @staticmethod
    def in_out(u):
        return u * u * (3 - 2 * u)

    @staticmethod
    def out_cubic(u):
        return 1 - (1 - u) ** 3

    @staticmethod
    def in_cubic(u):
        return u**3

    @staticmethod
    def out_elastic(u):
        if u in (0, 1):
            return u
        return 2 ** (-10 * u) * math.sin((u * 10 - 0.75) * (2 * math.pi) / 3) + 1

    @staticmethod
    def clamp(u):
        return max(0.0, min(1.0, u))

    @staticmethod
    def window(t, start, end):
        """t가 start~end 구간을 지나는 동안 0→1."""
        if end <= start:
            return 1.0 if t >= end else 0.0
        return max(0.0, min(1.0, (t - start) / (end - start)))


class palette:
    """네 엔진이 함께 쓰는 샘플 장면 색상."""

    sky_top = "#4f9be8"
    sky_bottom = "#d6ecfa"
    cloud = "#ffffff"
    cloud_shade = "#e3eefa"
    hill_far = "#8fcf7a"
    hill_near = "#57a84e"
    path = "#e9d9a6"
    plane = "#ffffff"
    plane_shade = "#d9dee6"
    trail = "#f6c945"
    ink = "#2b2b33"
    sun = "#ffe38a"


def bezier(p0: Point, p1: Point, p2: Point, p3: Point, u: float) -> Point:
    v = 1 - u
    x = v**3 * p0[0] + 3 * v * v * u * p1[0] + 3 * v * u * u * p2[0] + u**3 * p3[0]
    y = v**3 * p0[1] + 3 * v * v * u * p1[1] + 3 * v * u * u * p2[1] + u**3 * p3[1]
    return (x, y)


def path_points(ctrl: Sequence[Point], n: int = 80) -> list[Point]:
    """3차 베지어 제어점 4개를 n개 점으로 푼다."""
    return [bezier(*ctrl, i / (n - 1)) for i in range(n)]


# --------------------------------------------------------------------------- 프레임
@dataclass
class Frame:
    """한 장의 그림. Movie.frames()가 만들어 준다."""

    movie: "Movie"
    index: int
    t: float  # 초
    u: float  # 0~1 진행률
    image: Image.Image
    draw: ImageDraw.ImageDraw

    # -- 내부 좌표 변환 (0~1 비율 → 슈퍼샘플 픽셀)
    def _px(self, p: Point) -> tuple[float, float]:
        return (p[0] * self.movie._sw, p[1] * self.movie._sh)

    def _len(self, v: float) -> float:
        """굵기·반지름처럼 '720p 기준 픽셀'로 적은 값을 현재 해상도로 환산."""
        return v * self.movie._unit

    def boil_seed(self, salt: int = 0) -> int:
        """손그림의 '떨림'용 난수 씨앗. hold 프레임마다 바뀌어 선이 살아 움직인다."""
        return (self.index // self.movie.boil_hold) * 7919 + salt * 104729

    # -- 그리기
    def fill(self, color):
        self.draw.rectangle([0, 0, self.movie._sw, self.movie._sh], fill=hex_rgb(color))

    def gradient(self, top, bottom):
        self.image.paste(self.movie._gradient(top, bottom))

    def polygon(self, pts: Iterable[Point], fill, wobble: float = 0.0, salt: int = 0):
        pts = list(pts)
        if wobble:
            pts = self._jitter(pts, wobble, salt)
        self.draw.polygon([self._px(p) for p in pts], fill=hex_rgb(fill))

    def circle(self, c: Point, r: float, fill):
        x, y = self._px(c)
        rr = self._len(r)
        self.draw.ellipse([x - rr, y - rr, x + rr, y + rr], fill=hex_rgb(fill))

    def line(self, pts: Iterable[Point], width: float = 4, color=palette.ink, wobble: float = 1.5, salt: int = 0, closed: bool = False):
        """손으로 그은 듯 살짝 흔들리는 선. wobble=0이면 반듯한 선."""
        pts = list(pts)
        if closed:
            pts = pts + [pts[0]]
        pts = self._densify(pts)
        if wobble:
            pts = self._jitter(pts, wobble, salt)
        px = [self._px(p) for p in pts]
        w = max(1, int(round(self._len(width))))
        self.draw.line(px, fill=hex_rgb(color), width=w, joint="curve")
        r = w / 2
        for x, y in (px[0], px[-1]):  # 둥근 끝
            self.draw.ellipse([x - r, y - r, x + r, y + r], fill=hex_rgb(color))

    def dashed(self, pts: Sequence[Point], width: float = 4, color=palette.ink, dash: float = 0.02, gap: float = 0.014, upto: float = 1.0, wobble: float = 1.0, salt: int = 0):
        """점선. upto(0~1)까지만 그려 '그려지는' 효과를 낸다."""
        pts = self._densify(list(pts))
        n = max(2, int(len(pts) * ease.clamp(upto)))
        pts = pts[:n]
        seg: list[Point] = []
        acc = 0.0
        on = True
        for a, b in zip(pts, pts[1:]):
            if on:
                seg.append(a)
            acc += math.dist(a, b)
            if acc >= (dash if on else gap):
                if on and len(seg) > 1:
                    self.line(seg + [b], width, color, wobble, salt + len(seg))
                seg = []
                acc = 0.0
                on = not on
        if on and len(seg) > 1:
            self.line(seg, width, color, wobble, salt)

    def blob(self, c: Point, r: float, fill, lumps: int = 5, squash: float = 0.6, salt: int = 0, outline=None, outline_width: float = 3):
        """구름·덤불 같은 몽글몽글한 덩어리. r은 720p 기준 픽셀 반지름."""
        rnd = random.Random(salt)
        cx, cy = self._px(c)
        R = self._len(r)
        parts = []
        for i in range(lumps):
            off = (i - (lumps - 1) / 2) / max(1, lumps - 1)
            rr = R * (0.55 + 0.45 * rnd.random()) * (1 - 0.5 * abs(off))
            parts.append((cx + off * R * 1.9, cy - rr * 0.45 * rnd.random(), rr))
        base = R * 0.42
        box = [cx - R * 1.25, cy - base * 0.2, cx + R * 1.25, cy + base]
        if outline:
            ow = self._len(outline_width)
            for x, y, rr in parts:
                self.draw.ellipse([x - rr - ow, y - rr * squash - ow, x + rr + ow, y + rr * squash + ow], fill=hex_rgb(outline))
            self.draw.rounded_rectangle([box[0] - ow, box[1] - ow, box[2] + ow, box[3] + ow], radius=base * 0.6 + ow, fill=hex_rgb(outline))
        for x, y, rr in parts:
            self.draw.ellipse([x - rr, y - rr * squash, x + rr, y + rr * squash], fill=hex_rgb(fill))
        self.draw.rounded_rectangle(box, radius=base * 0.6, fill=hex_rgb(fill))  # 바닥을 평평하게

    def hatch(self, pts: Iterable[Point], color=palette.ink, spacing: float = 14, width: float = 1.5, angle: float = -35, salt: int = 0):
        """다각형 안을 빗금으로 칠한다(연필 음영)."""
        pts = [self._px(p) for p in pts]
        mask = Image.new("L", self.image.size, 0)
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        layer = Image.new("RGB", self.image.size, hex_rgb(color))
        lines = Image.new("L", self.image.size, 0)
        d = ImageDraw.Draw(lines)
        rnd = random.Random(self.boil_seed(salt))
        sp = max(2, self._len(spacing))
        w = max(1, int(self._len(width)))
        dx = math.tan(math.radians(angle)) * self.image.size[1]
        x = -abs(dx) - sp
        while x < self.image.size[0] + abs(dx) + sp:
            j = rnd.uniform(-sp * 0.2, sp * 0.2)
            d.line([(x + j, 0), (x + dx + j, self.image.size[1])], fill=255, width=w)
            x += sp
        self.image.paste(layer, mask=ImageChops.multiply(mask, lines))

    def text(self, s: str, at: Point, size: float = 40, color=palette.ink, anchor: str = "mm", bold: bool = False):
        """글자. 글꼴은 `cv font <파일>`로 지정한 것만 쓴다(임의 대체 금지). bold는 굵은 글꼴 파일을 쓴다."""
        font = self.movie._font(size, bold)
        self.draw.text(self._px(at), s, font=font, fill=hex_rgb(color), anchor=anchor)

    # -- 내부
    def _densify(self, pts: list[Point], step: float = 0.012) -> list[Point]:
        out: list[Point] = []
        for a, b in zip(pts, pts[1:]):
            n = max(1, int(math.dist(a, b) / step))
            out.extend((lerp(a[0], b[0], i / n), lerp(a[1], b[1], i / n)) for i in range(n))
        out.append(pts[-1])
        return out

    def _jitter(self, pts: list[Point], amount: float, salt: int) -> list[Point]:
        rnd = random.Random(self.boil_seed(salt))
        ax = amount / self.movie._base_w
        ay = amount / self.movie._base_h
        # 낮은 주파수의 흔들림: 이웃 점끼리 값을 이어 받아 선이 톱니처럼 깨지지 않게 한다.
        ox = oy = 0.0
        out = []
        for x, y in pts:
            ox = ox * 0.6 + rnd.uniform(-ax, ax) * 0.8
            oy = oy * 0.6 + rnd.uniform(-ay, ay) * 0.8
            out.append((x + ox, y + oy))
        return out


# --------------------------------------------------------------------------- 무비
class Movie:
    """프레임을 차례로 만들어 ffmpeg로 바로 넘겨 MP4를 쓴다."""

    def __init__(self, width: int | None = None, height: int | None = None, fps: int | None = None, duration: float | None = None, out: str | None = None, supersample: int = 2, boil_hold: int = 3, paper: float = 0.05):
        env = os.environ
        self.width = int(width or env.get("CV_WIDTH", 1280))
        self.height = int(height or env.get("CV_HEIGHT", 720))
        self.fps = int(fps or env.get("CV_FPS", 30))
        self.duration = float(duration or env.get("CV_DURATION", 5))
        self.out = Path(out or env.get("CV_OUT", "out/python/out.mp4"))
        self.ss = supersample
        self.boil_hold = max(1, round(boil_hold * self.fps / 30))  # 30fps 기준 3프레임마다 선이 바뀜
        self.paper = paper
        self._sw, self._sh = self.width * self.ss, self.height * self.ss
        # '720p 기준 픽셀' 단위 환산용
        self._base_w = 1280 if self.width >= self.height else 720
        self._base_h = self._base_w * self.height / self.width
        self._unit = self._sw / self._base_w
        self._grad_cache: dict = {}
        self._font_cache: dict = {}
        self._grain = self._make_grain() if paper else None
        self._proc = None

    @property
    def total_frames(self) -> int:
        return max(1, round(self.duration * self.fps))

    def frames(self) -> Iterator[Frame]:
        n = self.total_frames
        still_t = os.environ.get("CV_STILL_T", "")
        if still_t:  # `cv still`: 지정한 시각의 한 장만 PNG로 저장
            frame = self.still(float(still_t))
            yield frame
            self.out.parent.mkdir(parents=True, exist_ok=True)
            self.finish(frame.image).save(self.out)
            return
        # CV_FRAMES="시작:끝" 이면 그 구간의 프레임만 만든다(긴 영상을 여러 조각으로 나눠 동시에 렌더할 때 cv 명령이 쓴다).
        first, last = 0, n
        span = os.environ.get("CV_FRAMES", "")
        if span:
            a, _, b = span.partition(":")
            first, last = max(0, int(a or 0)), min(n, int(b or n))
        self._open()
        try:
            for i in range(first, last):
                img = Image.new("RGB", (self._sw, self._sh), "white")
                frame = Frame(self, i, i / self.fps, i / max(1, n - 1), img, ImageDraw.Draw(img))
                yield frame
                self._write(frame.image)
                if (i - first) % max(1, (last - first) // 5) == 0:
                    print(f"  프레임 {i + 1}/{n}", flush=True)
        finally:
            self.close()

    def still(self, t: float = 0.0) -> Frame:
        """영상 대신 한 장만 확인할 때. frame.image.save(...)로 저장한다."""
        n = self.total_frames
        i = min(n - 1, round(t * self.fps))
        img = Image.new("RGB", (self._sw, self._sh), "white")
        return Frame(self, i, i / self.fps, i / max(1, n - 1), img, ImageDraw.Draw(img))

    def finish(self, image: Image.Image) -> Image.Image:
        """슈퍼샘플 이미지를 최종 해상도로 줄이고 종이 질감을 얹는다."""
        out = image.resize((self.width, self.height), Image.LANCZOS)
        if self._grain is not None:
            out = ImageChops.multiply(out, self._grain)
        return out

    # -- 내부
    def _open(self):
        if self._proc is not None:
            return
        ffmpeg = os.environ.get("CV_FFMPEG") or "ffmpeg"
        self.out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{self.width}x{self.height}", "-r", str(self.fps), "-i", "-", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium", "-movflags", "+faststart", str(self.out)]
        try:
            self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        except FileNotFoundError:
            sys.exit("ffmpeg를 찾지 못했습니다. `cv doctor`로 확인하십시오.")

    def _write(self, image: Image.Image):
        self._proc.stdin.write(self.finish(image).tobytes())

    def close(self):
        if self._proc is None:
            return
        self._proc.stdin.close()
        code = self._proc.wait()
        self._proc = None
        if code != 0:
            sys.exit(f"ffmpeg 인코딩 실패(코드 {code})")

    def _gradient(self, top, bottom) -> Image.Image:
        key = (top, bottom)
        if key not in self._grad_cache:
            a, b = np.array(hex_rgb(top), float), np.array(hex_rgb(bottom), float)
            u = np.linspace(0, 1, self._sh)[:, None]
            col = (a * (1 - u) + b * u).astype(np.uint8)
            self._grad_cache[key] = Image.fromarray(np.repeat(col[:, None, :], self._sw, axis=1), "RGB")
        return self._grad_cache[key]

    def _make_grain(self) -> Image.Image:
        rng = np.random.default_rng(7)
        g = rng.normal(0, 1, (self.height, self.width)).astype(np.float32)
        img = Image.fromarray(np.clip(128 + g * 60, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.8))
        arr = np.asarray(img, np.float32) / 255.0
        arr = 1.0 - self.paper * 2 * (1 - arr)
        v = np.clip(arr * 255, 0, 255).astype(np.uint8)
        return Image.merge("RGB", (Image.fromarray(v),) * 3)

    def _font(self, size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
        path = os.environ.get("CV_FONT_PATH", "")
        bold_path = os.environ.get("CV_FONT_BOLD_PATH", "")
        if bold and bold_path and Path(bold_path).exists():
            path = bold_path
        if not path or not Path(path).exists():
            sys.exit("글꼴이 지정되지 않았습니다. 다른 글꼴로 대신 그리지 않습니다.\n  cv font <ttf/otf 경로> --family \"글꼴 이름\"  으로 지정한 뒤 다시 렌더하십시오.")
        px = max(1, int(round(size * self._unit)))
        if (path, px) not in self._font_cache:
            self._font_cache[(path, px)] = ImageFont.truetype(path, px)
        return self._font_cache[(path, px)]
