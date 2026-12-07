"""영상 아래쪽에 얹을 자막 띠(투명 PNG)를 만든다. `cv caption`이 부른다.

    python caption.py --height 720 --text "Python" --sub "손그림풍 2D" --font F.ttf [--font-bold B.ttf] --out cap.png

글꼴은 반드시 인자로 받은 파일만 쓴다(없으면 오류). 굵은 글꼴을 따로 주지 않으면 같은 글꼴로 쓴다.
"""
import argparse
import sys

from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("--height", type=int, required=True, help="영상 세로 픽셀(글자 크기 기준)")
ap.add_argument("--text", required=True)
ap.add_argument("--sub", default="")
ap.add_argument("--font", required=True)
ap.add_argument("--font-bold", default="")
ap.add_argument("--out", required=True)
a = ap.parse_args()

u = a.height / 720  # 720p 기준 1픽셀
try:
    title_font = ImageFont.truetype(a.font_bold or a.font, round(34 * u))
    sub_font = ImageFont.truetype(a.font, round(25 * u))
except OSError as e:
    sys.exit(f"글꼴 파일을 열 수 없습니다: {e}")

probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
tw = probe.textlength(a.text, font=title_font)
sw = probe.textlength(a.sub, font=sub_font) if a.sub else 0
gap = round(18 * u) if a.sub else 0
pad_x, pad_y, bar = round(30 * u), round(15 * u), round(5 * u)
h = round(34 * u * 1.25) + pad_y * 2
w = round(tw + sw + gap * 2 + (bar if a.sub else 0) + pad_x * 2)

img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=(24, 34, 58, 225))
mid = h / 2
x = pad_x
d.text((x, mid), a.text, font=title_font, fill=(255, 255, 255, 255), anchor="lm")
x += tw + gap
if a.sub:
    d.rounded_rectangle([x, mid - 13 * u, x + bar, mid + 13 * u], radius=bar // 2, fill=(240, 134, 58, 255))  # 주황 구분선
    x += bar + gap
    d.text((x, mid), a.sub, font=sub_font, fill=(226, 232, 242, 255), anchor="lm")
img.save(a.out)
