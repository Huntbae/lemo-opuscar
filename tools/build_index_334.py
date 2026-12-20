#!/usr/bin/env python3
"""모션 외 세 분류(해설 116 · 3D 117 · 인터랙티브 101 = 334건)의 색인을 만든다.

  python3 tools/build_index_334.py <awesome-opus5-5-videos/data/videos.json>

원문은 싣지 않는다. 링크·글자 수·기술 태그와, 키워드로 붙인 근사 분류(무엇을 만드는가 / 요청 형태)만 적는다.
번호는 분류 안에서 '영상 리메이크가 있는 건 먼저, 그다음 원본 데이터 순서'다(E=해설, T=3D, I=인터랙티브).
"""
import json, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "skill", "motion-graphic-director", "references", "index-334.md")
data = json.load(open(sys.argv[1], encoding="utf-8"))
CATS = [("explainer", "E", "해설"), ("3d", "T", "3D"), ("interactive", "I", "인터랙티브")]

KIND = {
    "explainer": [
        ("분해·구조 보기", r"explode|take apart|teardown|inside (a|an|the)|cutaway|cross[- ]section|분해|拆解|爆炸图|x-ray"),
        ("제품·서비스 설명", r"my (app|product|saas|startup|company|tool)|launch|promo|onboarding|landing|our product|brand|product video|宣传|サービス|제품"),
        ("데이터·역사·연표", r"history|timeline|\byears?\b|decade|century|data|statistics|chart|map|歴史|历史|发展史|연표|역사"),
        ("과학·원리 해설", r"how (does|do|it|a|an|the)|explain|explainer|why |physics|math|algorithm|neural|quantum|biology|chemistry|science|原理|科普|解説|원리|3blue1brown|manim"),
    ],
    "3d": [
        ("2D 런칭·모션 브리프(분류 오류로 보임)", r"<direction>|2d only|kinetic typography|showreel|motion graphics|モーショングラフィックス"),
        ("음악 연동 영상", r"music video|lyrics?|\btrack\b|\bbpm\b|on the beat|楽曲|歌詞|卡点|beat grid|song"),
        ("물체·기계 한 점", r"mechanical watch|helmet|engine|cannon|lamp|drink|elephant|pelican|bicycle|rocket|\bgpu\b|lego|enclosure|手机|fishbowl|fish ?tank|\blogos?\b|ロゴ|3d model of|3d asset|printable|taj mahal|skyraider"),
        ("이야기가 있는 단편", r"story|short film|animation video|cinematic journey|pixar|anime|horror|ホラー|动画视频|短編|narrat|film of"),
        ("장면·건축·세계", r"world|city|street|bridge|beach|castle|manor|house|pagoda|cathedral|tower|temple|landscape|planet|stadium|studio|scene|town|village|diorama|snow globe|office|middle-earth|大聖堂|天坛|东京|タワー|data cent|datacent|数据中心|room|滕王阁"),
    ],
    "interactive": [
        ("게임", r"\bgame\b|playable|multiplayer|arcade|racer|platformer|shooter|游戏|遊戲|ゲーム|minecraft|clone"),
        ("분해·탐색형 3D 설명", r"explode|x-ray|take(s)? itself apart|orbit|scrub|interactive 3d|interactive explainer|interactive html presentation|slider"),
        ("물리·시뮬레이션", r"simulat|physics|soft bod|navier|fluid|rube goldberg|marble|particle|jelly"),
        ("영상(트레일러·런칭·모션)", r"video|trailer|film|reel|motion design|动效|動画|映像"),
    ],
}


def kind(cat, it):
    l = it["prompt"].lower()
    for name, rx in KIND[cat]:
        if re.search(rx, l):
            return name
    return "그 밖"


def form(it):
    p = it["prompt"]; L = len(p)
    if it["prompt_partial"]:
        return "게시글만"
    if re.search(r"<(inputs|direction|structure|role|brief|rules)>|【|^#+ |\n- ", p) and L > 600:
        return "구획·명세형"
    if L >= 1500:
        return "구획·명세형"
    if L < 220:
        return "한 줄"
    return "서술형"


lines = ["# 334건 색인 (해설 · 3D · 인터랙티브)", "",
         "모션 분류(369건, `index-369.md`) 밖의 세 분류다. 같은 원본 저장소에 있다.",
         "번호는 분류 안에서 영상 리메이크가 있는 건이 먼저, 그다음은 원본 데이터 순서다. E=해설, T=3D, I=인터랙티브.",
         "프롬프트 원문은 싣지 않았다. 원문은 각 행의 Skillry 링크와 X 원문에서 본다.",
         "'무엇을 만드나'와 '요청 형태'는 `tools/build_index_334.py`가 키워드로 붙인 근사 분류다. 손으로 고치지 않았으므로 틀린 행이 있다.",
         "길이·화면비는 원본 데이터에 없다.", "",
         "출처: Skillry · yihui-dev/awesome-opus5-5-videos (MIT).", ""]
stats = {}
tables = []
for cat, pre, ko in CATS:
    xs = [i for i in data if i["category"] == cat]
    xs.sort(key=lambda i: (not i.get("has_remake")))
    kc, fc = collections.Counter(), collections.Counter()
    rows = []
    for n, it in enumerate(xs, 1):
        k, f = kind(cat, it), form(it); kc[k] += 1; fc[f] += 1
        tags = ", ".join(it.get("tech_tags") or []) or "-"
        link = f"[Skillry]({it['skillry_url']})" if it.get("skillry_url") else "-"
        if it.get("post_url"):
            link += f" · [X]({it['post_url']})"
        rows.append(f"| {pre}{n} | @{it['author']} | {tags} | {k} | {f} | {len(it['prompt'])} | {'있음' if it.get('has_remake') else '-'} | {link} |")
    stats[cat] = dict(n=len(xs), kind=dict(kc.most_common()), form=dict(fc.most_common()),
                      remake=sum(1 for i in xs if i.get("has_remake")))
    lines += [f"## {ko} {len(xs)}건 요약", "",
              "- 무엇을 만드나: " + ", ".join(f"{k} {v}" for k, v in kc.most_common()),
              "- 요청 형태: " + ", ".join(f"{k} {v}" for k, v in fc.most_common()), ""]
    tables += [f"## {ko} 표", "", "| # | 작성자 | 기술 태그 | 무엇을 만드나 | 요청 형태 | 글자 수 | 리메이크 | 보기 |", "|---|---|---|---|---|---|---|---|"] + rows + [""]
open(OUT, "w", encoding="utf-8").write("\n".join(lines + tables) + "\n")
json.dump(stats, sys.stdout, ensure_ascii=False, indent=1)
