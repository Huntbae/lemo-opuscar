"""cvkit.sketch3d — 손그림풍 3D.

상자·원기둥·구를 원근 투영으로 그리고, 깊이 버퍼로 가려진 면과 선을 지운다.
면은 빛 방향에 따라 밝기를 달리하고 어두운 면에는 빗금을, 모서리에는 살짝 흔들리는 연필 선을 긋는다.

    from cvkit.sketch3d import Sketch3D

    s = Sketch3D(frame, target=(0, 1, 0), az=-0.4, el=0.4, radius=16)   # 프레임마다 새로 만든다
    s.floor(-8, 8, -3, 3, "#ece6d8")
    s.box((0, 0.5, 0), (2, 1, 1), "#4472C4")
    s.cyl((3, 0.5, 0), 0.5, 1.0, "#3FA672")
    x, y, ok = s.project((0, 1.2, 0))        # 3D 점이 화면 어디에 찍히는지(0~1 비율) — 안내선·꼬리표에 쓴다

좌표: x 오른쪽, y 위, z 앞(카메라 쪽). az는 카메라가 정면에서 좌우로 돈 각도, el은 올려다본 높이 각도(라디안).
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw

from . import hex_rgb

_BOX_V = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], float) * 0.5
_BOX_F = [(4, 5, 6, 7), (1, 0, 3, 2), (5, 1, 2, 6), (0, 4, 7, 3), (3, 7, 6, 2), (0, 1, 5, 4)]  # 바깥에서 보아 반시계 방향
_BOX_N = np.array([[0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]], float)
_BOX_E = {}
for _fi, _f in enumerate(_BOX_F):
    for _k in range(4):
        _BOX_E.setdefault(frozenset((_f[_k], _f[(_k + 1) % 4])), []).append(_fi)
_BOX_E = [(tuple(sorted(k)), v) for k, v in _BOX_E.items()]


def _roty(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


class Sketch3D:
    def __init__(self, frame, target=(0, 1, 0), az=0.0, el=0.4, radius=15.0, fov=30.0, center=(0.5, 0.5), alpha=1.0,
                 paper=(245, 241, 231), ink="#2b2b33", light=(-0.35, 0.85, 0.45), line=1.6, wobble=0.9, hatch=True):
        m = frame.movie
        self.frame = frame
        self.img = frame.image
        self.W, self.H = m._sw, m._sh
        self.unit = m._unit
        self.z = np.zeros((self.H, self.W), np.float32)  # 1/깊이 (클수록 가까움)
        ce = math.cos(el)
        tgt = np.array(target, float)
        self.pos = tgt + radius * np.array([math.sin(az) * ce, math.sin(el), math.cos(az) * ce])
        fwd = tgt - self.pos
        fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, [0.0, 1.0, 0.0])
        right /= np.linalg.norm(right)
        self.R = np.stack([right, np.cross(right, fwd), fwd])
        self.F = (self.H / 2) / math.tan(math.radians(fov) / 2)
        self.cx, self.cy = center[0] * self.W, center[1] * self.H
        self.alpha = max(0.0, min(1.0, alpha))
        self.paper = np.array(hex_rgb(paper), float)
        self.ink = self._mix(np.array(hex_rgb(ink), float))
        L = np.array(light, float)
        self.L = L / np.linalg.norm(L)
        self.lw = max(1, int(round(line * self.unit)))
        self.wob = wobble * self.unit
        self.use_hatch = hatch
        self._salt = 0
        self._H = None

    # ------------------------------------------------------------------ 도우미
    def _mix(self, rgb):
        return tuple(int(v) for v in (self.paper + (np.asarray(rgb, float) - self.paper) * self.alpha))

    def _cam(self, P):
        c = (np.asarray(P, float) - self.pos) @ self.R.T
        return c[:, 0], c[:, 1], c[:, 2]

    def project(self, p):
        """3D 점 → 화면 비율 좌표 (x, y, 카메라 앞에 있는가)."""
        x, y, z = self._cam([p])
        if z[0] < 0.2:
            return 0.0, 0.0, False
        return float((self.cx + self.F * x[0] / z[0]) / self.W), float((self.cy - self.F * y[0] / z[0]) / self.H), True

    def _hatch(self):
        """화면 전체 크기의 빗금 무늬(선이 지나는 화소가 True). 손떨림 주기마다 새로 만든다."""
        m = self.frame.movie
        seed = self.frame.boil_seed(991)
        cache = getattr(m, "_hatch3d", None)
        if cache and cache[0] == seed:
            return cache[1]
        img = Image.new("L", (self.W, self.H), 0)
        d = ImageDraw.Draw(img)
        rnd = random.Random(seed)
        sp = 8.5 * self.unit
        w = max(1, int(round(1.0 * self.unit)))
        dx = math.tan(math.radians(-35)) * self.H
        x = -abs(dx) - sp
        while x < self.W + abs(dx) + sp:
            j = rnd.uniform(-sp * 0.22, sp * 0.22)
            d.line([(x + j, 0), (x + dx + j, self.H)], fill=255, width=w)
            x += sp
        arr = np.asarray(img) > 0
        m._hatch3d = (seed, arr)
        return arr

    def _fill(self, P, rgb, hatch=0.0, const_iz=None):
        """다각형 면 하나를 깊이 검사하며 칠한다. (화면 좌표 x, y, 깊이 평면 계수)를 돌려준다. 화면 밖이면 None."""
        xc, yc, zc = self._cam(P)
        if zc.min() < 0.3:
            return None
        sx, sy = self.cx + self.F * xc / zc, self.cy - self.F * yc / zc
        x0, x1 = max(0, int(math.floor(sx.min()))), min(self.W, int(math.ceil(sx.max())) + 1)
        y0, y1 = max(0, int(math.floor(sy.min()))), min(self.H, int(math.ceil(sy.max())) + 1)
        if const_iz is not None:
            coef = (0.0, 0.0, const_iz)
        else:
            A = np.column_stack([sx, sy, np.ones(len(sx))])
            coef = tuple(np.linalg.lstsq(A, 1.0 / zc, rcond=None)[0])
        if x1 - x0 < 1 or y1 - y0 < 1:
            return sx, sy, coef
        mask = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(mask).polygon([(float(a - x0), float(b - y0)) for a, b in zip(sx, sy)], fill=255)
        m = np.asarray(mask) > 0
        iz = (coef[0] * np.arange(x0, x1, dtype=np.float32)[None, :] + coef[1] * np.arange(y0, y1, dtype=np.float32)[:, None] + coef[2]).astype(np.float32)
        zb = self.z[y0:y1, x0:x1]
        vis = m & (iz > zb)
        if vis.any():
            zb[vis] = iz[vis]
            self.img.paste(self._mix(rgb), (x0, y0), Image.fromarray(vis.view(np.uint8) * 255))
            if hatch > 0 and self.use_hatch:
                hv = vis & self._hatch()[y0:y1, x0:x1]
                if hv.any():
                    dark = np.asarray(rgb, float) * (1 - 0.42 * hatch)
                    self.img.paste(self._mix(dark), (x0, y0), Image.fromarray(hv.view(np.uint8) * 255))
        return sx, sy, coef

    def _stroke(self, pts, coef, closed=False, width=None, color=None):
        """연필 선. pts는 화면 화소 좌표 [(x, y), ...]. 선도 깊이 검사를 거쳐 가려진 부분은 그리지 않는다."""
        self._salt += 1
        pts = [(float(a), float(b)) for a, b in pts]
        if closed:
            pts = pts + [pts[0]]
        step = 26 * self.unit
        dense = []
        for a, b in zip(pts, pts[1:]):
            n = max(1, int(math.dist(a, b) / step))
            dense.extend((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n))
        dense.append(pts[-1])
        if self.wob:
            rnd = random.Random(self.frame.boil_seed(self._salt))
            ox = oy = 0.0
            out = []
            for x, y in dense:
                ox = ox * 0.6 + rnd.uniform(-self.wob, self.wob) * 0.8
                oy = oy * 0.6 + rnd.uniform(-self.wob, self.wob) * 0.8
                out.append((x + ox, y + oy))
            dense = out
        w = width or self.lw
        pad = w + 2
        xs, ys = [p[0] for p in dense], [p[1] for p in dense]
        x0, x1 = max(0, int(min(xs)) - pad), min(self.W, int(max(xs)) + pad + 1)
        y0, y1 = max(0, int(min(ys)) - pad), min(self.H, int(max(ys)) + pad + 1)
        if x1 - x0 < 1 or y1 - y0 < 1:
            return
        mask = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(mask).line([(x - x0, y - y0) for x, y in dense], fill=255, width=w, joint="curve")
        m = np.asarray(mask) > 0
        iz = (coef[0] * np.arange(x0, x1, dtype=np.float32)[None, :] + coef[1] * np.arange(y0, y1, dtype=np.float32)[:, None] + coef[2]) * np.float32(1.004)
        zb = self.z[y0:y1, x0:x1]
        vis = m & (iz > zb)
        if vis.any():
            zb[vis] = iz[vis]
            self.img.paste(self.ink if color is None else self._mix(hex_rgb(color)), (x0, y0), Image.fromarray(vis.view(np.uint8) * 255))

    def _shade(self, rgb, n, emit=False):
        """면의 방향에 따른 색과 빗금 세기."""
        if emit:
            return np.asarray(rgb, float), 0.0
        d = float(np.dot(n, self.L))
        return np.asarray(rgb, float) * (0.72 + 0.28 * max(0.0, d)), (0.9 if d < 0.1 else 0.0)

    def _world(self, local, pos, yaw, xf):
        P = np.asarray(local, float)
        if yaw:
            P = P @ _roty(yaw).T
        P = P + np.asarray(pos, float)
        if xf is not None:  # 묶음 변환: (세로축 회전각, 옮길 위치)
            if xf[0]:
                P = P @ _roty(xf[0]).T
            P = P + np.asarray(xf[1], float)
        return P

    def _front(self, P, n):
        return float(np.dot(n, P[0] - self.pos)) < 0

    # ------------------------------------------------------------------ 도형
    def box(self, pos, size, color, yaw=0.0, xf=None, emit=False, outline=True):
        V = self._world(_BOX_V * np.asarray(size, float), pos, yaw, xf)
        rot = _roty(yaw).T @ (_roty(xf[0]).T if xf is not None and xf[0] else np.eye(3)) if (yaw or (xf is not None and xf[0])) else None
        rgb = hex_rgb(color)
        done = {}
        for fi, f in enumerate(_BOX_F):
            n = _BOX_N[fi] if rot is None else _BOX_N[fi] @ rot
            P = V[list(f)]
            if not self._front(P, n):
                continue
            col, h = self._shade(rgb, n, emit)
            r = self._fill(P, col, h)
            if r is not None:
                done[fi] = r[2]
        if not outline or not done:
            return
        xc, yc, zc = self._cam(V)
        if zc.min() < 0.3:
            return
        sx, sy = self.cx + self.F * xc / zc, self.cy - self.F * yc / zc
        for (a, b), faces in _BOX_E:
            fi = next((k for k in faces if k in done), None)
            if fi is not None:
                self._stroke([(sx[a], sy[a]), (sx[b], sy[b])], done[fi])

    def cyl(self, pos, r, h, color, axis="y", xf=None, emit=False, seg=14, outline=True):
        ang = np.arange(seg) * (2 * math.pi / seg)
        c, s = np.cos(ang) * r, np.sin(ang) * r
        half = np.full(seg, h / 2)
        if axis == "y":
            lo, hi, ax = np.column_stack([c, -half, s]), np.column_stack([c, half, s]), np.array([0, 1.0, 0])
        elif axis == "x":
            lo, hi, ax = np.column_stack([-half, c, s]), np.column_stack([half, c, s]), np.array([1.0, 0, 0])
        else:
            lo, hi, ax = np.column_stack([c, s, -half]), np.column_stack([c, s, half]), np.array([0, 0, 1.0])
        lo, hi = self._world(lo, pos, 0, xf), self._world(hi, pos, 0, xf)
        if xf is not None and xf[0]:
            ax = ax @ _roty(xf[0]).T
        rgb = hex_rgb(color)
        ctr = (lo.mean(0) + hi.mean(0)) / 2
        front, coefs = [], {}
        for i in range(seg):
            j = (i + 1) % seg
            P = np.array([lo[i], lo[j], hi[j], hi[i]])
            n = P.mean(0) - ctr
            n -= ax * np.dot(n, ax)
            n /= np.linalg.norm(n) or 1.0
            if not self._front(P, n):
                front.append(False)
                continue
            front.append(True)
            col, hh = self._shade(rgb, n, emit)
            rr = self._fill(P, col, hh)
            if rr is not None:
                coefs[i] = rr[2]
        for ring, n in ((hi, ax), (lo, -ax)):
            vis_cap = self._front(ring, n)
            xc, yc, zc = self._cam(ring)
            if zc.min() < 0.3:
                continue
            sx, sy = self.cx + self.F * xc / zc, self.cy - self.F * yc / zc
            if vis_cap:
                col, hh = self._shade(rgb, n, emit)
                rr = self._fill(ring, col, hh)
                if rr is not None and outline:
                    self._stroke(list(zip(sx, sy)), rr[2], closed=True)
            elif outline and any(front):
                A = np.column_stack([sx, sy, np.ones(seg)])
                coef = tuple(np.linalg.lstsq(A, 1.0 / zc, rcond=None)[0])
                if all(front):
                    self._stroke(list(zip(sx, sy)), coef, closed=True)
                else:  # 앞을 향한 옆면이 이어진 구간의 테두리만
                    start = next(i for i in range(seg) if front[i] and not front[i - 1])
                    run = []
                    for k in range(seg):
                        i = (start + k) % seg
                        if not front[i]:
                            break
                        run.append((sx[i], sy[i]))
                        last = (i + 1) % seg
                    run.append((sx[last], sy[last]))
                    self._stroke(run, coef)
        if outline and coefs and not all(front):  # 좌우 윤곽선: 앞면과 뒷면이 만나는 세로 모서리
            xl, yl, zl = self._cam(lo)
            xh, yh, zh = self._cam(hi)
            if min(zl.min(), zh.min()) > 0.3:
                for i in range(seg):
                    if front[i] == front[i - 1]:
                        continue
                    q = i if front[i] else (i - 1) % seg
                    if q in coefs:
                        self._stroke([(self.cx + self.F * xl[i] / zl[i], self.cy - self.F * yl[i] / zl[i]), (self.cx + self.F * xh[i] / zh[i], self.cy - self.F * yh[i] / zh[i])], coefs[q])

    def sphere(self, pos, r, color, squash=1.0, xf=None, emit=False, outline=True):
        c = self._world([[0.0, 0.0, 0.0]], pos, 0, xf)
        xc, yc, zc = self._cam(c)
        if zc[0] - r < 0.3:
            return
        cx, cy = self.cx + self.F * xc[0] / zc[0], self.cy - self.F * yc[0] / zc[0]
        rx = self.F * r / zc[0]
        up = abs(self.R[2][1])  # 카메라가 위에서 내려다보는 정도
        ry = rx * math.sqrt((squash * math.sqrt(1 - up * up)) ** 2 + up * up)
        n = 24
        pts2 = [(cx + rx * math.cos(k * math.tau / n), cy + ry * math.sin(k * math.tau / n)) for k in range(n)]
        # 화면에 그릴 타원을 3D 점으로 되돌리지 않고, 중심보다 조금 앞의 깊이를 가진 판으로 다룬다.
        iz = 1.0 / (zc[0] - 0.4 * r)
        x0, x1 = max(0, int(cx - rx) - 1), min(self.W, int(cx + rx) + 2)
        y0, y1 = max(0, int(cy - ry) - 1), min(self.H, int(cy + ry) + 2)
        if x1 - x0 < 1 or y1 - y0 < 1:
            return
        mask = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(mask).polygon([(a - x0, b - y0) for a, b in pts2], fill=255)
        m = np.asarray(mask) > 0
        zb = self.z[y0:y1, x0:x1]
        vis = m & (iz > zb)
        if vis.any():
            zb[vis] = iz
            rgb = np.asarray(hex_rgb(color), float) * (1.0 if emit else 0.93)
            self.img.paste(self._mix(rgb), (x0, y0), Image.fromarray(vis.view(np.uint8) * 255))
        if outline:
            self._stroke(pts2, (0.0, 0.0, iz), closed=True)

    def floor(self, x0, x1, z0, z1, color, outline=True, y=0.0):
        """바닥 판."""
        P = np.array([[x0, y, z1], [x1, y, z1], [x1, y, z0], [x0, y, z0]], float)
        r = self._fill(P, np.asarray(hex_rgb(color), float))
        if r is not None and outline:
            self._stroke(list(zip(r[0], r[1])), r[2], closed=True)

    def patch(self, pts, color, hatch=0.0, y=0.006):
        """바닥에 깔리는 얼룩(그림자 등). pts는 [(x, z), ...] — 위에서 보아 반시계 방향이 아니어도 된다."""
        P = np.array([[a, y, b] for a, b in pts], float)
        self._fill(P, np.asarray(hex_rgb(color), float), hatch)
