#!/usr/bin/env python3
"""세로 숏폼(1080x1920)과 썸네일을 본편의 재료로 다시 엮는다.

재료: 내용 파일(JSON), 설계도(spec), 실사 배경판 폴더(plate_%05d.jpg), 문장별 음성 폴더(001.wav…), 배경음악.
본편을 잘라 붙이지 않고, 글자가 없는 원본 재료(배경판·현장 영상) 위에 세로 화면용 글을 새로 얹는다.

  A형  문제 → 해결 → 성과   (도입 전 현장 영상 2컷 + 도입 후 현장 영상 2컷(없으면 3D 공정 2컷) + 성과 숫자 + 마무리)
  B형  공정 따라가기        (전체 라인 + 공정 단계 전부 + 마무리)
  thumb 썸네일 2종          (본편용 1280x720, 숏폼용 1080x1920)

예) python shorts_build.py 내용.json --spec spec.json --plates out/plates/x --voices v_st_M1 --bgm bgm.wav \
        --font a.ttf --font-bold b.ttf --kind A --steps vision,pallet --out 숏폼A.mp4
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import wave

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("content")
ap.add_argument("--spec", required=True)
ap.add_argument("--plates", required=True)
ap.add_argument("--voices", default="")
ap.add_argument("--bgm", default="")
ap.add_argument("--font", required=True)
ap.add_argument("--font-bold", required=True)
ap.add_argument("--kind", choices=["A", "B", "thumb"], required=True)
ap.add_argument("--steps", default="", help="A형·썸네일에 쓸 공정 focus 이름 둘(쉼표)")
ap.add_argument("--before", default="0,1", help="A형에 쓸 도입 전 현장 영상 번호 둘(0부터, 쉼표)")
ap.add_argument("--after", default="0,1", help="A형에 쓸 도입 후 현장 영상 번호 둘(도입 후 영상 구간이 있으면 3D 장면 대신 쓴다)")
ap.add_argument("--out", required=True, help="영상 파일. thumb 는 이름 앞머리(…_본편용.jpg, …_숏폼용.jpg)")
ap.add_argument("--work", default="")
ap.add_argument("--fps", type=int, default=24)
a = ap.parse_args()

C = json.load(open(a.content, encoding="utf8"))
S = json.load(open(a.spec, encoding="utf8"))
FPS = a.fps
W, H = 1080, 1920
VX, VY, VS = 40, 478, 1000  # 영상 창(정사각)
BG, INK, NAVY, BLUE, ORANGE, GRAY, LINE = "#F5F2EA", "#2B3140", "#44546A", "#4472C4", "#ED7D31", "#7F8794", "#D9DEE6"
WORK = a.work or (os.path.splitext(a.out)[0] + "_work")
os.makedirs(WORK, exist_ok=True)


def F(size, bold=False):
    return ImageFont.truetype(a.font_bold if bold else a.font, size)


def sec(t):
    return next(s for s in C["sections"] if s["type"] == t)


def secs(t):
    return [s for s in C["sections"] if s["type"] == t]


def span(name=None, typ=None):
    for s in S["sections"]:
        if (name and s["name"] == name) or (typ and s.get("type") == typ):
            return s["t0"], s["t1"]
    raise KeyError(name or typ)


def as_list(v):
    return v if isinstance(v, list) else [v]


NAR = [n["text"].strip() for n in S["narration"]]


def voice(text):
    """본편에서 이미 읽은 문장이면 그 음성 파일과 길이를 돌려준다."""
    if not a.voices or text is None:
        return None, 0.0
    t = text.strip()
    if t not in NAR:
        return None, 0.0
    f = os.path.join(a.voices, f"{NAR.index(t) + 1:03d}.wav")
    if not os.path.exists(f):
        return None, 0.0
    with wave.open(f) as w:
        return f, w.getnframes() / w.getframerate()


def wrap(d, text, font, width):
    lines, cur = [], ""
    for word in text.split(" "):
        t = (cur + " " + word).strip()
        if d.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def chip(d, xy, text, color, size=34):
    f = F(size, True)
    w = d.textlength(text, font=f)
    x, y = xy
    d.rounded_rectangle([x, y, x + w + 44, y + size + 26], radius=(size + 26) // 2, fill=color)
    d.text((x + 22, y + 11), text, font=f, fill="#FFFFFF")
    return x + w + 44


def base_card(headline, tag=None, tag_color=NAVY, title=None, caption=None, dots=None, window=True):
    """세로 화면의 글 층. window=True 면 영상 창 자리를 뚫어 둔다."""
    im = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 16], fill=NAVY)
    d.text((60, 58), C.get("program", ""), font=F(34, True), fill=BLUE)
    d.text((56, 108), C["company"], font=F(96, True), fill=INK)
    y = 250
    for ln in wrap(d, headline, F(54), W - 120)[:3]:
        d.text((60, y), ln, font=F(54), fill=NAVY)
        y += 72
    d.rectangle([60, VY - 30, 200, VY - 23], fill=ORANGE)
    if window:
        mask = Image.new("L", (W, H), 255)
        ImageDraw.Draw(mask).rounded_rectangle([VX, VY, VX + VS, VY + VS], radius=36, fill=0)
        im.putalpha(mask)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([VX - 3, VY - 3, VX + VS + 3, VY + VS + 3], radius=38, outline=NAVY, width=5)
        if tag:
            chip(d, (VX + 28, VY + 28), tag, tag_color)
    y = VY + VS + 40
    if title:
        d.text((60, y), title, font=F(68, True), fill=INK)
        y += 98
    if caption:
        for ln in wrap(d, caption, F(52), W - 120)[:3]:
            d.text((60, y), ln, font=F(52), fill=NAVY)
            y += 72
    if dots:
        i, n = dots
        x0 = W / 2 - (n * 34 - 14) / 2
        for k in range(n):
            d.ellipse([x0 + k * 34, 1812, x0 + k * 34 + 20, 1832], fill=ORANGE if k == i else LINE)
    d.text((60, 1862), "총괄주관 한국로봇사용자협회", font=F(28), fill=GRAY)
    return im


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg 실패:\n" + " ".join(cmd) + "\n" + r.stderr[-1500:])


ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]
PADC = "0x" + BG[1:]


def cam_center(t):
    keys = S["view3d"]["camera"]
    c = keys[0]["center"]
    for k in keys:
        if k["t"] <= t + 1e-6:
            c = k["center"]
    return c


def seg_plate(i, t0, dur, card, mode="crop", fade=""):
    png = os.path.join(WORK, f"card{i:02d}.png")
    card.save(png)
    out = os.path.join(WORK, f"seg{i:02d}.mp4")
    n0 = int(round(t0 * FPS))
    if mode == "crop":
        cx = cam_center(t0 + 2.0)[0] * 1280
        x0 = int(max(0, min(1280 - 720, cx - 360)))
        vf = f"crop=720:720:{x0}:0,scale={VS}:{VS}:flags=lanczos"
    else:
        vf = (f"split[p][q];[p]scale={VS}:{VS}:force_original_aspect_ratio=increase,crop={VS}:{VS},boxblur=24:2,eq=brightness=-0.06[b];"
              f"[q]scale={VS}:-2:flags=lanczos[f];[b][f]overlay=0:(H-h)/2")
    fc = (f"[0:v]{vf},tpad=stop_mode=clone:stop_duration=4,pad={W}:{H}:{VX}:{VY}:color={PADC}[v];[v][1:v]overlay=0:0{fade}[o]")
    run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-start_number", str(n0), "-i", os.path.join(a.plates, "plate_%05d.jpg"),
         "-i", png, "-filter_complex", fc, "-map", "[o]", "-t", f"{dur:.3f}", *ENC, out])
    return out


def seg_clip(i, file, start, dur, card, fade="", crop=None):
    png = os.path.join(WORK, f"card{i:02d}.png")
    card.save(png)
    out = os.path.join(WORK, f"seg{i:02d}.mp4")
    cr = f"crop=iw*{crop[2]}:ih*{crop[3]}:iw*{crop[0]}:ih*{crop[1]}," if crop else ""  # 원본에 박힌 자막·표식을 피해 일부만 쓸 때
    vf = f"fps={FPS},{cr}scale='if(gt(a,1),-2,{VS})':'if(gt(a,1),{VS},-2)':flags=lanczos,crop={VS}:{VS},eq=saturation=1.05:contrast=1.03"
    fc = f"[0:v]{vf},tpad=stop_mode=clone:stop_duration=4,pad={W}:{H}:{VX}:{VY}:color={PADC}[v];[v][1:v]overlay=0:0{fade}[o]"
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{dur + 0.5:.3f}", "-i", file, "-i", png,
         "-filter_complex", fc, "-map", "[o]", "-t", f"{dur:.3f}", *ENC, out])
    return out


def seg_frames(i, frames_dir, dur, fade=""):
    out = os.path.join(WORK, f"seg{i:02d}.mp4")
    vf = "format=yuv420p" + fade
    run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(frames_dir, "%04d.jpg"), "-vf", vf, "-t", f"{dur:.3f}", *ENC, out])
    return out


def kpi_text(it):
    v = it["value"]
    dec = it.get("decimals", 0 if float(v).is_integer() else 1)
    return it.get("prefix", ""), float(v), dec


def kpi_frames(i, dur, headline):
    """성과 숫자가 차오르는 장면."""
    kp = sec("kpi")
    items = kp["items"][:3]
    base = base_card(headline, window=False).convert("RGB")
    d = ImageDraw.Draw(base)
    ch, gap, y0 = 330, 24, VY
    for k, it in enumerate(items):
        y = y0 + k * (ch + gap)
        d.rounded_rectangle([VX, y, VX + VS, y + ch], radius=30, fill="#FFFFFF", outline=LINE, width=3)
        col = ORANGE if it.get("accent") == "orange" else BLUE
        d.rounded_rectangle([VX, y, VX + 14, y + ch], radius=6, fill=col)
        d.text((VX + 54, y + 36), it["label"], font=F(44, True), fill=INK)
        d.text((VX + 54, y + ch - 78), it.get("detail", ""), font=F(36), fill=GRAY)
    foot = kp.get("footnote", "")
    yy = y0 + 3 * (ch + gap) + 6
    for ln in wrap(d, foot, F(28), W - 120)[:2]:
        d.text((60, yy), ln, font=F(28), fill=GRAY)
        yy += 40
    yy += 26
    for cap in as_list(kp.get("caption", []))[:2]:
        for ln in wrap(d, cap, F(46), W - 120)[:2]:
            d.text((60, yy), ln, font=F(46), fill=NAVY)
            yy += 62
    fd = os.path.join(WORK, f"kpi{i:02d}")
    shutil.rmtree(fd, ignore_errors=True)
    os.makedirs(fd)
    n = int(round(dur * FPS))
    big = F(150, True)
    for f in range(n):
        t = f / FPS
        im = base.copy()
        dd = ImageDraw.Draw(im)
        for k, it in enumerate(items):
            pre, val, dec = kpi_text(it)
            u = min(1.0, max(0.0, (t - 0.35 - 0.45 * k) / 1.3))
            u = 1 - (1 - u) ** 3
            s = f"{pre}{val * u:.{dec}f}%"
            col = ORANGE if it.get("accent") == "orange" else BLUE
            wv = dd.textlength(f"{pre}{val:.{dec}f}%", font=big)
            dd.text((VX + VS - 56 - wv, y0 + k * (ch + gap) + 72), s, font=big, fill=col)
        im.save(os.path.join(fd, f"{f + 1:04d}.jpg"), quality=92)
    return fd


def closing_frames(i, dur):
    cl = sec("closing")
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 16], fill=NAVY)
    y = 700
    for ln in wrap(d, cl["line"], F(72, True), W - 160):
        w = d.textlength(ln, font=F(72, True))
        d.text(((W - w) / 2, y), ln, font=F(72, True), fill=INK)
        y += 100
    d.rectangle([W / 2 - 80, y + 20, W / 2 + 80, y + 28], fill=ORANGE)
    y += 80
    w = d.textlength(C["company"], font=F(64, True))
    d.text(((W - w) / 2, y), C["company"], font=F(64, True), fill=BLUE)
    y += 130
    for ln in cl.get("credits", []):
        w = d.textlength(ln, font=F(34), )
        d.text(((W - w) / 2, y), ln, font=F(34), fill=GRAY)
        y += 54
    w = d.textlength(C.get("program", ""), font=F(30))
    d.text(((W - w) / 2, 1790), C.get("program", ""), font=F(30), fill=GRAY)
    fd = os.path.join(WORK, f"close{i:02d}")
    shutil.rmtree(fd, ignore_errors=True)
    os.makedirs(fd)
    for f in range(int(round(dur * FPS))):
        im.save(os.path.join(fd, f"{f + 1:04d}.jpg"), quality=92)
    return fd


def tour_windows():
    t0, t1 = span(typ="tour")
    steps = sec("tour")["steps"]
    ov = (t1 - t0) - sum(s.get("dur", 6.5) for s in steps)
    out, t = {}, t0 + ov
    for k, s in enumerate(steps):
        out[s["focus"]] = (k, s, t, s.get("dur", 6.5))
        t += s.get("dur", 6.5)
    return (t0, ov), out


def kpi_badge():
    it = sec("kpi")["items"][0]
    pre, val, dec = kpi_text(it)
    return f"{it['label']} {pre}{val:.{dec}f}%"


# --------------------------------------------------------------------------- 썸네일
if a.kind == "thumb":
    (ot0, ov), tw = tour_windows()
    pick = [s for s in a.steps.split(",") if s] or [list(tw)[len(tw) // 2]]
    k, st, t, dur = tw[pick[0]]
    plate = Image.open(os.path.join(a.plates, f"plate_{int(round((t + dur * 0.62) * FPS)):05d}.jpg")).convert("RGB")
    intro = sec("intro")
    # 본편용 1280x720
    im = plate.resize((1280, 720), Image.LANCZOS)
    shade = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for x in range(820):
        sd.line([(x, 0), (x, 720)], fill=(27, 33, 48, int(235 * (1 - (x / 820) ** 2.2))))
    im = Image.alpha_composite(im.convert("RGBA"), shade)
    d = ImageDraw.Draw(im)
    chip(d, (56, 52), C.get("program", ""), BLUE, 24)
    d.text((54, 128), C["company"], font=F(104, True), fill="#FFFFFF")
    y = 268
    for ln in wrap(d, intro["title"], F(50, True), 600)[:3]:
        d.text((58, y), ln, font=F(50, True), fill="#FFFFFF")
        y += 68
    bf = F(46, True)
    bt = kpi_badge()
    bw = d.textlength(bt, font=bf)
    d.rounded_rectangle([56, 586, 56 + bw + 64, 586 + 84], radius=42, fill=ORANGE)
    d.text((88, 603), bt, font=bf, fill="#FFFFFF")
    im.convert("RGB").save(a.out + "_본편용.jpg", quality=93)
    # 숏폼용 1080x1920
    card = base_card(intro["title"], tag=None, title=st["title"], caption=None)
    cx = cam_center(t + 2.0)[0] * 1280
    x0 = int(max(0, min(1280 - 720, cx - 360)))
    sq = plate.crop((x0, 0, x0 + 720, 720)).resize((VS, VS), Image.LANCZOS)
    full = Image.new("RGB", (W, H), BG)
    full.paste(sq, (VX, VY))
    full = Image.alpha_composite(full.convert("RGBA"), card)
    d = ImageDraw.Draw(full)
    bf = F(64, True)
    bw = d.textlength(bt, font=bf)
    d.rounded_rectangle([60, 1650, 60 + bw + 84, 1650 + 116], radius=58, fill=ORANGE)
    d.text((102, 1674), bt, font=bf, fill="#FFFFFF")
    full.convert("RGB").save(a.out + "_숏폼용.jpg", quality=93)
    print("썸네일 2종 →", a.out + "_본편용.jpg", a.out + "_숏폼용.jpg")
    sys.exit(0)

# --------------------------------------------------------------------------- 숏폼
segs, audio, T = [], [], 0.0  # audio: (파일, 시작 초)
FADE_IN = f",fade=t=in:st=0:d=0.3"


def add(path, dur, lines):
    """영상 조각을 잇고, 그 조각에서 읽을 문장 음성을 올린다."""
    global T
    segs.append(path)
    t = T + 0.25
    for f, ln in lines:
        if f:
            audio.append((f, t))
            t += ln + 0.45
    T += dur


def need(lines, floor=3.2, tail=0.5):
    return max(floor, 0.25 + sum(ln + 0.45 for f, ln in lines if f) - 0.45 + tail) if any(f for f, _ in lines) else floor


(ot0, ov), tw = tour_windows()
intro, tour, cl = sec("intro"), sec("tour"), sec("closing")
n = 0
if a.kind == "A":
    v = [voice(as_list(intro["caption"])[0])]
    d0 = need(v, 4.0)
    add(seg_plate(n, 0.7, d0, base_card(intro["title"], caption=as_list(intro["caption"])[0]), mode="fit", fade=FADE_IN), d0, v)
    n += 1
    bf = next((s for s in secs("footage") if "전" in s.get("tag", "")), None)
    if bf:
        cdir = os.path.dirname(os.path.abspath(a.content))
        for c in [bf["clips"][int(x)] for x in a.before.split(",") if x.strip() and int(x) < len(bf["clips"])][:2]:
            cap = as_list(c.get("caption", ""))[0]
            v = [voice(cap)]
            dd = need(v, 3.6)
            src = c["file"] if os.path.isabs(c["file"]) else os.path.normpath(os.path.join(cdir, c["file"]))
            add(seg_clip(n, src, c.get("start", 0.0), dd, base_card(bf["headline"], tag=bf["tag"], tag_color=NAVY, title=c.get("label"), caption=cap), crop=c.get("crop")), dd, v)
            n += 1
    af = next((s for s in secs("footage") if "후" in s.get("tag", "")), None)
    if af:  # 도입 후 현장 영상이 있으면 3D 장면 대신 실제 모습을 쓴다
        cdir = os.path.dirname(os.path.abspath(a.content))
        for c in [af["clips"][int(x)] for x in a.after.split(",") if x.strip() and int(x) < len(af["clips"])][:2]:
            cap = as_list(c.get("caption", ""))[0]
            v = [voice(cap)]
            dd = need(v, 3.6)
            src = c["file"] if os.path.isabs(c["file"]) else os.path.normpath(os.path.join(cdir, c["file"]))
            add(seg_clip(n, src, c.get("start", 0.0), dd, base_card(af["headline"], tag=af["tag"], tag_color=BLUE, title=c.get("label"), caption=cap), crop=c.get("crop")), dd, v)
            n += 1
    pick = [s for s in a.steps.split(",") if s] or list(tw)[-2:]
    tag3 = "3D 미리 보기" if "3D" in tour.get("headline", "") else "도입 후"
    for name in ([] if af else pick[:2]):
        k, st, t, dur = tw[name]
        cap = as_list(st["caption"])[0]
        v = [voice(cap)]
        dd = min(dur - 1.0, need(v, 4.2))
        add(seg_plate(n, t + 1.0, dd, base_card(tour["headline"], tag=tag3, tag_color=BLUE, title=st["title"], caption=cap)), dd, v)
        n += 1
    kp = sec("kpi")
    v = [voice(c) for c in as_list(kp["caption"])[:2]]
    dd = need(v, 5.5, tail=0.9)
    add(seg_frames(n, kpi_frames(n, dd, kp["headline"]), dd), dd, v)
    n += 1
else:
    fl = secs("flow")
    head = fl[0]["headline"] if fl else tour["headline"]
    cap = tour.get("overview_caption", "")
    v = [voice(cap)]
    d0 = min(ov, need(v, 4.0))
    add(seg_plate(n, ot0 + 0.3, d0, base_card(head, tag="전체 라인", tag_color=NAVY, title=tour["headline"], caption=cap), mode="fit", fade=FADE_IN), d0, v)
    n += 1
    N = len(tw)
    for name, (k, st, t, dur) in tw.items():
        caps = as_list(st["caption"])[:2]
        vs = [voice(c) for c in caps]
        d1 = min(dur - 2.0, need([vs[0]], 2.6, tail=0.2)) if len(caps) > 1 else dur
        parts = [(caps[0], vs[0], t, d1)] + ([(caps[1], vs[1], t + d1, dur - d1)] if len(caps) > 1 else [])
        for cap, vv, tt, dd in parts:
            card = base_card(head, tag=f"공정 {k + 1:02d}", tag_color=ORANGE if k == N - 1 else BLUE, title=st["title"], caption=cap, dots=(k, N))
            add(seg_plate(n, tt, dd, card), dd, [vv])
            n += 1
v = [voice(as_list(cl["caption"])[0])]
dd = need(v, 3.4, tail=1.0)
add(seg_frames(n, closing_frames(n, dd), dd, fade=f",fade=t=out:st={dd - 0.45:.2f}:d=0.45"), dd, v)

lst = os.path.join(WORK, "list.txt")
open(lst, "w").write("".join(f"file '{os.path.abspath(s)}'\n" for s in segs))
silent = os.path.join(WORK, "silent.mp4")
run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent])

cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", silent]
fc, mix = [], []
for j, (f, t) in enumerate(audio):
    cmd += ["-i", f]
    fc.append(f"[{j + 1}:a]aresample=48000,adelay={int(t * 1000)}|{int(t * 1000)}[a{j}]")
    mix.append(f"[a{j}]")
if a.bgm:
    cmd += ["-i", a.bgm]
    j = len(audio)
    fc.append(f"[{j + 1}:a]aresample=48000,atrim=0:{T:.3f},volume=0.20,afade=t=in:st=0:d=0.8,afade=t=out:st={T - 1.2:.3f}:d=1.2[bg]")
    mix.append("[bg]")
if mix:
    fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,apad,atrim=0:{T:.3f},loudnorm=I=-16:TP=-1.5:LRA=11[ao]")
    cmd += ["-filter_complex", ";".join(fc), "-map", "0:v", "-map", "[ao]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", a.out]
else:
    cmd += ["-c", "copy", a.out]
run(cmd)
print(json.dumps({"out": a.out, "seconds": round(T, 2), "segments": len(segs), "voiced": len(audio)}, ensure_ascii=False))
