#!/usr/bin/env python3
"""229건 색인과 통계를 다시 만든다.

사용법:
  git clone --depth 1 https://github.com/yihui-dev/awesome-opus5-5-videos /tmp/aov
  python3 tools/build_index.py /tmp/aov/data/videos.json

출력: skill/motion-graphic-director/references/index-229.md, 표준출력에 통계(JSON)
프롬프트 형태 분류는 정규식 휴리스틱 + 수동 보정(OVERRIDE)이며 근사치다.
"""
import json, re, sys, os
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "skill", "motion-graphic-director", "references", "index-229.md")
meta = json.load(open(os.path.join(HERE, "page_meta.json"), encoding="utf-8"))
data = json.load(open(sys.argv[1], encoding="utf-8"))
pool = {i["slug"][-6:]: i for i in data if i["category"] == "motion" and i.get("has_remake")}

NAMES = {
    "P": "게시글만(프롬프트 미공개)", "A": "쇼릴 한 줄", "B": "제품·런칭 요청",
    "K": "자유 위임·콘셉트 한 줄", "H": "스타일·기법 지정", "C": "서술형 연출 지시",
    "D": "디렉터 브리프(구획형)", "F": "타임라인·스토리보드 명세", "E": "풀 프로덕션·기술 명세",
    "G": "변수 템플릿", "I": "음악·가사 동기화",
}
ORDER = "ABKHCDFEGIP"
# 게시글 안에 프롬프트가 들어 있거나 휴리스틱이 틀린 건의 수동 보정(직접 읽고 판정)
OVERRIDE = {5: "K", 14: "C", 30: "G", 41: "C", 47: "E", 97: "K", 127: "C", 133: "B",
            165: "B", 198: "F", 216: "B", 225: "K"}
TS = re.compile(r"\d{1,2}(?:[:.]\d{1,2})?\s*s?\s*[–\-—~]\s*\d{1,2}(?:[:.]\d{1,2})?\s*(?:s|sec|seconds|초)?\b")


def classify(n, it):
    if n in OVERRIDE:
        return OVERRIDE[n]
    p = it["prompt"]; l = p.lower(); L = len(p)
    if it["prompt_partial"]:
        return "P"
    if "<direction>" in l or "<inputs>" in l or "<structure>" in l:
        return "D"
    if "{{" in p:
        return "G"
    if L > 2500 and len(TS.findall(p)) >= 4:
        return "F"
    if re.search(r"music video|lyrics?\b|\bmv\b|楽曲|song\b|dubstep|bpm", l) and not re.search(r"saas|launch video", l):
        return "I"
    if re.search(r"showreel|show reel|incredible motion designer|résumé reel|resume reel|motion reel|what an incredible|how good a graphic designer|ne kadar iyi|高级审美", l):
        return "A"
    if L > 1500:
        return "E"
    if re.search(r"saas|launch|promo|product|\bad\b|pitch|demo video|teaser|app\b|website|portfolio|studio|brand|company|startup|platform|reel con|vidéo sympa|video para meu produto|宣传片|tanıtacak", l):
        return "B"
    if re.search(r"style|스타일|風|pixel|픽셀|origami|doodle|hand[- ]drawn|paper|comic|anime|risograph|oscilloscope|drawing|crt|film grain|wizard|mosaic|samurai|stickman|fractal", l):
        return "H"
    return "K" if L < 220 else "C"


items = []
for n, (sid, du, a) in enumerate(zip(meta["ids"], meta["dur"], meta["asp"]), 1):
    it = dict(pool[sid]); it.update(n=n, dur=du, asp=a); it["arch"] = classify(n, it); items.append(it)


def cnt(rx):
    return sum(1 for it in items if re.search(rx, it["prompt"], re.I))


full = sorted(len(it["prompt"]) for it in items if not it["prompt_partial"])
stats = {
    "total": len(items),
    "arch": {NAMES[k]: sum(1 for it in items if it["arch"] == k) for k in ORDER},
    "duration": dict(Counter("15초 이하" if x <= 15 else "16~30초" if x <= 30 else "31~60초" if x <= 60 else "61~120초" if x <= 120 else "120초 초과" for x in meta["dur"])),
    "aspect": dict(Counter(meta["asp"])),
    "tech_tags": dict(Counter(t for it in items for t in it["tech_tags"]).most_common()),
    "full_prompts": len(full), "full_median_chars": full[len(full) // 2],
    "full_le_200": sum(1 for x in full if x <= 200), "full_ge_1500": sum(1 for x in full if x >= 1500),
    "mentions": {
        "Remotion": cnt(r"remotion"), "HyperFrames": cnt(r"hyper\s?frames?"), "Playwright": cnt("playwright"),
        "ffmpeg": cnt("ffmpeg"), "Python": cnt(r"python|numpy"), "ElevenLabs": cnt(r"eleven\s?labs"),
        "Gemini/Lyria": cnt(r"gemini|lyria"), "BPM 명시": cnt(r"\bbpm\b"), "120 BPM": cnt(r"120\s?bpm"),
        "seek(t)": cnt(r"seek\("), "스틸·접촉 인화지 검수": cnt(r"contact sheet|one frame per beat|still per|representative frames|スクリーンショット一覧"),
        "루프": cnt(r"\bloop"), "go all out 계열": cnt(r"go all out|go crazy|go wild|all out"),
        "showreel/résumé": cnt(r"showreel|résumé|resume"), "실제 자산·저장소 근거": cnt(r"real (product|screenshots?|assets?|website|brand)|actual (assets|product)|codebase|repo\b|landing page|design tokens?"),
    },
}

ASP = {"L": "가로", "P": "세로", "S": "정사각"}
lines = ["# 229건 전체 색인", "",
         "갤러리 표시 순서 그대로다. 프롬프트 원문은 싣지 않았다. 원문은 각 행의 Skillry 링크(영상·프롬프트)와 X 원문에서 본다.",
         "프롬프트 형태는 `tools/build_index.py`의 휴리스틱과 수동 보정으로 붙인 근사 분류다(유형 설명은 `archetypes.md`).", "",
         "출처: Skillry · yihui-dev/awesome-opus5-5-videos (MIT). 길이·화면비는 갤러리 표시값.", "",
         "## 형태별 번호", ""]
for k in ORDER:
    ns_ = [str(it["n"]) for it in items if it["arch"] == k]
    if ns_:
        lines.append(f"- **{NAMES[k]}** ({len(ns_)}건): " + ", ".join(ns_))
lines += ["", "## 전체 표", "", "| # | 작성자 | 길이 | 화면 | 기술 태그 | 프롬프트 형태 | 글자 수 | 보기 |", "|---|---|---|---|---|---|---|---|"]
for it in items:
    lines.append(f"| {it['n']} | @{it['author']} | {it['dur']}초 | {ASP[it['asp']]} | {', '.join(it['tech_tags'])} | {NAMES[it['arch']]} | {len(it['prompt'])} | [Skillry]({it['skillry_url']}) · [X]({it['post_url']}) |")
open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print(json.dumps(stats, ensure_ascii=False, indent=1))
