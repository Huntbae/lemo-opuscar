// Three.js 렌더: 작은 정적 서버로 index.html을 열고, 시각을 한 프레임씩 지정해 캔버스를 PNG로 받아 MP4로 묶는다.
//   node render.mjs            프레임 고정 렌더(cv render three)
//   node render.mjs --serve    실시간 미리보기 서버(cv preview three)
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {launchBrowser, openPipeEncoder, renderEnv} from '../../tools/lib.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const threeDir = path.dirname(path.dirname(require.resolve('three')));  // node_modules/three
const s = renderEnv();
const MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.hdr': 'application/octet-stream', '.wasm': 'application/wasm', '.css': 'text/css'};

const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x');
  let file;
  if (url.pathname === '/__cv_font') file = (url.searchParams.has('bold') ? s.fontBoldPath || s.fontPath : s.fontPath) || '';
  else if (url.pathname.startsWith('/vendor/three/')) file = path.join(threeDir, url.pathname.slice('/vendor/three/'.length));
  else file = path.join(here, url.pathname === '/' ? 'index.html' : url.pathname);
  // 서버 폴더 밖으로 나가는 경로는 막는다.
  const allowed = url.pathname === '/__cv_font' || path.resolve(file).startsWith(threeDir) || path.resolve(file).startsWith(here);
  if (!allowed || !file || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.statusCode = 404; res.end('not found'); return; }
  res.setHeader('Content-Type', MIME[path.extname(file).toLowerCase()] || 'application/octet-stream');
  res.setHeader('Cache-Control', 'no-store');
  fs.createReadStream(file).pipe(res);
});
const serve = process.argv.includes('--serve');
await new Promise(r => server.listen(serve ? Number(process.env.CV_PORT || 5177) : 0, '127.0.0.1', r));
const {port} = server.address();
const query = `scene=${encodeURIComponent(s.scene)}&w=${s.width}&h=${s.height}&fps=${s.fps}&d=${s.duration}${s.fontPath ? `&font=${encodeURIComponent(s.fontFamily || 'CVFont')}` : ''}${s.fontPath && s.fontBoldPath ? `&fontb=${encodeURIComponent(s.fontBoldFamily || 'CVFontBold')}` : ''}`;

if (serve) {
  console.log(`미리보기: http://127.0.0.1:${port}/?${query}\n(마우스로 끌면 시점이 돌아갑니다. 끝내려면 Ctrl+C)`);
} else {
  let browser;
  let exitCode = 0;
  try {
    // 먼저 기본 방식(GPU)으로 열고, WebGL을 만들지 못하면 소프트웨어 렌더러로 한 번 더 연다.
    let page, st;
    for (const gl of ['', 'swiftshader']) {
      browser = await launchBrowser({width: s.width, height: s.height, webgl: true, gl});
      page = await browser.newPage();
      page.on('pageerror', e => console.error('  [브라우저 오류]', e.message));
      await page.goto(`http://127.0.0.1:${port}/?${query}&capture=1`, {waitUntil: 'load', timeout: 120000});
      await page.waitForFunction(() => window.__cv && window.__cv.state !== 'loading', {timeout: 120000});
      st = await page.evaluate(() => ({state: window.__cv.state, error: window.__cv.error}));
      if (st.state === 'ready' || gl === 'swiftshader' || !/webgl|context/i.test(st.error)) break;
      console.log('  GPU로 WebGL을 열지 못해 소프트웨어 렌더러로 다시 시도합니다.');
      await browser.close().catch(() => {});
    }
    if (st.state !== 'ready') throw new Error(st.error || '장면을 불러오지 못했습니다.');
    const gl = await page.evaluate(() => { const c = document.querySelector('canvas'); const g = c.getContext('webgl2'); const e = g.getExtension('WEBGL_debug_renderer_info'); return e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown'; });
    console.log(`  WebGL: ${gl}`);

    if (process.env.CV_STILL_T) {  // `cv still`: 지정한 시각의 한 장만 PNG로 저장
      const dataUrl = await page.evaluate(t => window.__cv.renderFrame(t), Number(process.env.CV_STILL_T));
      fs.mkdirSync(path.dirname(s.out), {recursive: true});
      fs.writeFileSync(s.out, Buffer.from(dataUrl.slice(dataUrl.indexOf(',') + 1), 'base64'));
      await browser.close();
      server.close();
      process.exit(0);
    }
    const total = Math.max(1, Math.round(s.duration * s.fps));
    const enc = openPipeEncoder({fps: s.fps, out: s.out});
    for (let i = 0; i < total; i++) {
      const dataUrl = await page.evaluate(t => window.__cv.renderFrame(t), i / s.fps);
      await enc.write(Buffer.from(dataUrl.slice(dataUrl.indexOf(',') + 1), 'base64'));
      if (i % Math.max(1, Math.round(total / 10)) === 0) console.log(`  프레임 ${i + 1}/${total}`);
    }
    await enc.close();
  } catch (e) {
    console.error(`  Three.js 렌더 오류: ${e.message}`);
    exitCode = 1;
  } finally {
    await browser?.close().catch(() => {});
    server.close();
  }
  process.exit(exitCode);
}
