#!/usr/bin/env node
/* 결정론 HTML 영상(window.seek(t) 구현 페이지)을 프레임 단위로 찍는다.
 *
 *   node render.cjs <index.html> --out frames [--sub 4] [--fps 60] [--start 0] [--end 8]
 *   node render.cjs <index.html> --stills beats --out stills      # 박마다 1장(검수용)
 *   node render.cjs <index.html> --stills 0,1,2.5,4.5 --out stills
 *   node render.cjs <index.html> --stills beats --out stills --safe ".line > span"   # 안전 여백을 넘는 글자 찾기
 *
 * 페이지 규약: window.FILM = {width,height,fps,duration,bpm}, window.seek(t) (동기 또는 Promise).
 * --sub N: 출력 프레임 하나를 N개의 부분 프레임으로 찍는다(encode.sh 가 합쳐 모션블러를 만든다).
 *          보통 4, 빠르게 휘두르는 장면에서 겹쳐 보이면 8.
 * --safe <CSS 선택자>: 스틸을 찍을 때마다 그 요소들의 실제 위치를 재서, 안전 여백(1920×1080 기준 좌우 150px·상하 90px,
 *          --safe-x / --safe-y 로 변경)을 넘는 것을 알려 준다. 실제 글꼴로 잰 값이다. 지나가는 중인 요소는 걸려도 무시한다.
 * 페이지에서 스크립트 오류가 나면 끝에 목록을 출력하고 종료 코드 2로 끝난다.
 * 필요: Node 18+, playwright (npm i -D playwright && npx playwright install chromium)
 */
const path = require("path"), fs = require("fs"), { pathToFileURL } = require("url");

function loadPlaywright() {
  try { return require("playwright"); } catch (_) {}
  try {
    const root = require("child_process").execSync("npm root -g", { stdio: ["ignore", "pipe", "ignore"] }).toString().trim();
    return require(path.join(root, "playwright"));
  } catch (_) {}
  console.error("playwright 를 찾지 못했습니다. 설치: npm i -D playwright && npx playwright install chromium");
  process.exit(1);
}

function args(argv) {
  const o = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith("--")) { const k = a.slice(2); const v = argv[i + 1] && !argv[i + 1].startsWith("--") ? argv[++i] : "1"; o[k] = v; }
    else o._.push(a);
  }
  return o;
}

(async () => {
  const o = args(process.argv.slice(2));
  if (!o._[0]) { console.error("사용법: node render.cjs <index.html> --out <폴더> [--sub 4] [--stills beats|t1,t2,...]"); process.exit(1); }
  const html = path.resolve(o._[0]);
  const out = path.resolve(o.out || "frames");
  fs.mkdirSync(out, { recursive: true });

  const { chromium } = loadPlaywright();
  let browser;
  try { browser = await chromium.launch({ channel: "chrome" }); } catch (_) { browser = await chromium.launch(); }
  const probe = await browser.newPage();
  await probe.goto(pathToFileURL(html).href + "?render=1");
  await probe.waitForFunction(() => typeof window.seek === "function" && window.FILM, null, { timeout: 15000 });
  const film = await probe.evaluate(() => window.FILM);
  await probe.close();

  const W = +(o.width || film.width), H = +(o.height || film.height);
  const fps = +(o.fps || film.fps || 60), sub = Math.max(1, +(o.sub || 1));
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: +(o.scale || 1) });
  const errs = [];                                   // 페이지의 스크립트 오류를 모아 끝에 알린다
  page.on("pageerror", (e) => errs.push(String(e.message || e)));
  page.on("console", (m) => { if (m.type() === "error") errs.push(m.text()); });
  await page.goto(pathToFileURL(html).href + "?render=1");
  await page.waitForFunction(() => typeof window.seek === "function");
  await page.evaluate(() => document.fonts && document.fonts.ready);
  await page.evaluate(() => window.ready || null);     // 페이지가 글꼴·사진 준비를 window.ready 로 알리면 기다린다
  const shot = async (t, file) => {
    await page.evaluate(async (tt) => { await window.seek(tt); }, t);
    await page.screenshot({ path: file, type: "jpeg", quality: +(o.quality || 92) });
  };

  if (o.stills) {
    let times;
    if (o.stills === "beats") { const b = 60 / (film.bpm || 120); times = []; for (let t = 0; t < film.duration - 1e-6; t += b) times.push(+t.toFixed(4)); }
    else times = o.stills.split(",").map(Number).filter((x) => !Number.isNaN(x));
    const mx = +(o["safe-x"] || 150) * W / 1920, my = +(o["safe-y"] || 90) * H / 1080; let flagged = 0;
    for (let i = 0; i < times.length; i++) {
      await shot(times[i], path.join(out, `s_${String(i + 1).padStart(4, "0")}_t${times[i].toFixed(2)}.jpg`));
      if (o.safe) {
        const bad = await page.evaluate(({ sel, mx, my, W, H }) => [...document.querySelectorAll(sel)].map((e) => {
          const cs = getComputedStyle(e); if (cs.visibility === "hidden" || cs.display === "none" || +cs.opacity < 0.05) return null;
          const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2 || r.right < 0 || r.left > W || r.bottom < 0 || r.top > H) return null;
          if (!(r.left < mx || r.right > W - mx || r.top < my || r.bottom > H - my)) return null;
          return `${(e.textContent || e.id || e.tagName).trim().slice(0, 24)} [${Math.round(r.left)},${Math.round(r.top)} → ${Math.round(r.right)},${Math.round(r.bottom)}]`;
        }).filter(Boolean), { sel: o.safe, mx, my, W, H });
        if (bad.length) { flagged += bad.length; console.log(`  안전 여백 밖 (t=${times[i].toFixed(2)}): ` + bad.join(" · ")); }
      }
    }
    console.log(`스틸 ${times.length}장 → ${out}` + (o.safe ? ` · 안전 여백을 넘는 요소 ${flagged}건` : ""));
  } else {
    const start = +(o.start || 0), end = +(o.end || film.duration);
    const n = Math.round((end - start) * fps);        // [start, end) 구간: 끝 프레임을 중복해 찍지 않는다(루프 안전)
    let idx = 0; const total = n * sub, t0 = Date.now();
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < sub; j++) {
        await shot(start + (i + j / sub) / fps, path.join(out, `f_${String(idx++).padStart(6, "0")}.jpg`));
      }
      if (i % Math.max(1, Math.floor(n / 10)) === 0) process.stdout.write(`\r${Math.round((idx / total) * 100)}% (${idx}/${total})`);
    }
    console.log(`\n프레임 ${total}장(출력 ${n}프레임 × 부분 ${sub}) → ${out}  ${((Date.now() - t0) / 1000).toFixed(1)}초`);
    fs.writeFileSync(path.join(out, "render.json"), JSON.stringify({ fps, sub, frames: n, width: W, height: H, start, end }));
  }
  await browser.close();
  if (errs.length) {
    console.error(`스크립트 오류 ${errs.length}건:`);
    [...new Set(errs)].slice(0, 10).forEach((e) => console.error("  - " + e));
    process.exit(2);
  }
})().catch((e) => { console.error(e); process.exit(1); });
