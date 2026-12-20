/* 사진 창·글줄 도우미 — 실물 사진과 글자를 쓰는 영상에서 꺼내 쓴다.
 * 쓰는 법: <script src="photo-type.js"></script> 를 영화 스크립트보다 먼저 넣는다. 화면 크기는 window.FILM 에서 읽는다.
 * 모두 "시각 t 를 넣으면 같은 그림"이 되는 순수 함수다(타이머·난수 없음).
 *
 * HTML 약속
 *   사진 층:  <div class="photo" id="pA"><img src="img/a.jpg"></div>   (div 는 화면 전체 크기, position:absolute; inset:0; overflow:hidden)
 *   글줄:     <div class="line" id="l1"><span>문장</span></div>         (div 는 overflow:hidden — 이 상자가 마스크 선이다)
 */
(function (g) {
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const span = (t, a, b) => clamp((t - a) / (b - a), 0, 1);
  const easeOut = (x) => 1 - Math.pow(1 - x, 3);
  const easeIO = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
  const $ = (e) => (typeof e === "string" ? document.getElementById(e) : e);

  /* 사진 층을 (x, y, w, h) 사각형, 모서리 r 로 잘라 보여 준다. 도형이 창이 되고 사진은 그 안에만 보인다.
   * 배경이 어수선한 사진은 화면 가득 쓰지 말고 이 창 안에 넣는다. */
  function clipTo(layer, x, y, w, h, r) {
    const W = g.FILM.width, H = g.FILM.height;
    $(layer).style.clipPath = `inset(${y}px ${W - x - w}px ${H - y - h}px ${x}px round ${Math.max(0, r)}px)`;
  }

  /* 사진의 초점(fx, fy: 0~1, 사진 안에서 보여 주고 싶은 곳)이 화면의 (cx, cy)에 오도록 놓는다.
   * photo = { W: 원본 너비, H: 원본 높이, fx, fy }, scale = 원본 대비 배율. 창이 움직여도 피사체가 창 가운데에 남는다. */
  function focus(layer, photo, cx, cy, scale) {
    const im = $(layer).firstElementChild;
    im.style.position = "absolute"; im.style.left = "0"; im.style.top = "0";
    im.style.width = photo.W * scale + "px"; im.style.height = photo.H * scale + "px";
    im.style.transform = `translate(${cx - photo.fx * photo.W * scale}px, ${cy - photo.fy * photo.H * scale}px)`;
  }

  /* 창을 꽉 채우는 가장 작은 배율(사진이 창보다 작아 빈 곳이 생기지 않게). */
  function coverScale(photo, w, h) { return Math.max(w / photo.W, h / photo.H); }

  /* 글줄이 마스크 선 아래에서 올라오고(tin), 위로 빠진다(tout, 없으면 남는다). 흐려지거나 사라지는 대신 '지나간다'. */
  function riseLine(line, t, tin, tout, opt) {
    const o = Object.assign({ inDur: 0.32, outDur: 0.22, travel: 112 }, opt || {});
    const box = $(line), sp = box.firstElementChild;
    const a = easeOut(span(t, tin, tin + o.inDur));
    const b = tout == null ? 0 : easeIO(span(t, tout, tout + o.outDur));
    sp.style.display = "inline-block";
    sp.style.transform = `translateY(${(1 - a) * o.travel - b * o.travel}%)`;
    box.style.visibility = a <= 0 || b >= 1 ? "hidden" : "visible";
  }

  /* 글꼴과 사진이 다 준비된 뒤에 끝나는 약속. window.ready 에 넣어 두면 render.cjs 가 기다린 뒤 촬영한다.
   * families 예: ['10px "MyFont 700"'] */
  function whenReady(families) {
    return Promise.all([
      ...(families || []).map((f) => document.fonts.load(f)),
      document.fonts.ready,
      ...[...document.images].map((i) => (i.decode ? i.decode().catch(() => {}) : 0)),
    ]);
  }

  g.MGD = Object.assign(g.MGD || {}, { clipTo, focus, coverScale, riseLine, whenReady, span, easeOut, easeIO, clamp });
})(window);
