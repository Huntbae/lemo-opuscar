#!/usr/bin/env python3
"""사진 몇 장을 천천히 움직이는 영상으로 바꾼다(확대·이동 + 겹쳐 넘기기). 외부 서비스 없이 로컬에서만 돈다.

예) python photo_motion.py a.jpg b.jpg c.jpg --captions "대상 부품|기존 설비|현장 전경" --title "㈜회사" \
        --font a.ttf --font-bold b.ttf --out 사진영상.mp4
"""
import argparse
import os
import shutil
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("images", nargs="+")
ap.add_argument("--captions", default="")
ap.add_argument("--title", default="")
ap.add_argument("--note", default="제공 사진 영상화")
ap.add_argument("--font", required=True)
ap.add_argument("--font-bold", required=True)
ap.add_argument("--sec", type=float, default=4.6, help="사진 한 장을 보여 주는 시간")
ap.add_argument("--fade", type=float, default=0.7)
ap.add_argument("--fps", type=int, default=24)
ap.add_argument("--out", required=True)
a = ap.parse_args()

W, H, K = 1280, 720, 2  # K배 크기로 그려 두고 잘라 내면 움직임이 매끄럽다
caps = [c.strip() for c in a.captions.split("|")] if a.captions else []


def stage(path):
    im = Image.open(path).convert("RGB")
    bg = im.resize((W * K, int(W * K * im.height / im.width)), Image.BILINEAR)
    if bg.height < H * K:
        bg = im.resize((int(H * K * im.width / im.height), H * K), Image.BILINEAR)
    x, y = (bg.width - W * K) // 2, (bg.height - H * K) // 2
    bg = bg.crop((x, y, x + W * K, y + H * K)).resize((W // 4, H // 4)).filter(ImageFilter.GaussianBlur(9)).resize((W * K, H * K), Image.BILINEAR)
    bg = ImageEnhance.Brightness(bg).enhance(0.55)
    box = (int(W * K * 0.86), int(H * K * 0.86))
    r = min(box[0] / im.width, box[1] / im.height)
    fg = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
    px, py = (W * K - fg.width) // 2, (H * K - fg.height) // 2
    sh = Image.new("L", (W * K, H * K), 0)
    ImageDraw.Draw(sh).rectangle([px + 14, py + 18, px + fg.width + 14, py + fg.height + 18], fill=150)
    bg = Image.composite(Image.new("RGB", bg.size, "#000000"), bg, sh.filter(ImageFilter.GaussianBlur(22)))
    ImageDraw.Draw(bg).rectangle([px - 6, py - 6, px + fg.width + 5, py + fg.height + 5], fill="#FFFFFF")
    bg.paste(fg, (px, py))
    return bg


def frame(st, u, k):
    z = 1.0 + 0.075 * u
    w, h = W * K / z, H * K / z
    dx = (W * K - w) * (0.5 + (0.32 if k % 2 == 0 else -0.32) * (u - 0.5))
    dy = (H * K - h) * (0.5 + (0.2 if k % 3 == 0 else -0.2) * (u - 0.5))
    return st.resize((W, H), Image.LANCZOS, box=(dx, dy, dx + w, dy + h))


def label(im, k):
    d = ImageDraw.Draw(im, "RGBA")
    fb, f = ImageFont.truetype(a.font_bold, 30), ImageFont.truetype(a.font, 24)
    if a.title:
        t = a.title
        w, w2 = d.textlength(t, font=fb), d.textlength(a.note, font=f)
        d.rounded_rectangle([36, 30, 36 + w + w2 + 62, 30 + 56], radius=28, fill=(43, 49, 64, 225))
        d.text((58, 41), t, font=fb, fill="#FFFFFF")
        d.text((36 + w + 38, 46), a.note, font=f, fill=(215, 222, 235, 255))
    if k < len(caps) and caps[k]:
        w = d.textlength(caps[k], font=fb)
        d.rounded_rectangle([36, H - 92, 36 + w + 48, H - 34], radius=29, fill=(68, 114, 196, 235))
        d.text((60, H - 80), caps[k], font=fb, fill="#FFFFFF")
    return im


work = tempfile.mkdtemp(prefix="photo_motion_")  # 결과 폴더에 작업 찌꺼기를 남기지 않는다
stages = [stage(p) for p in a.images]
n, nf = int(a.sec * a.fps), int(a.fade * a.fps)
step = n - nf
total = step * len(stages) + nf
for f in range(total):
    k = min(len(stages) - 1, f // step)
    loc = f - k * step
    im = label(frame(stages[k], loc / n, k), k)
    if k > 0 and loc < nf:  # 앞 사진과 겹쳐 넘긴다
        prev = label(frame(stages[k - 1], (loc + step) / n, k - 1), k - 1)
        im = Image.blend(prev, im, (loc + 1) / (nf + 1))
    if f < 8:
        im = Image.blend(Image.new("RGB", (W, H), "#000000"), im, (f + 1) / 9)
    if total - f <= 10:
        im = Image.blend(Image.new("RGB", (W, H), "#000000"), im, (total - f) / 11)
    im.save(os.path.join(work, f"{f + 1:04d}.jpg"), quality=93)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps), "-i", os.path.join(work, "%04d.jpg"), "-c:v", "libx264", "-preset", "medium",
                "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.out], check=True)
shutil.rmtree(work, ignore_errors=True)
print(f"{a.out}  {total / a.fps:.1f}초  사진 {len(stages)}장")
