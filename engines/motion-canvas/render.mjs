// Motion Canvas 헤드리스 렌더: Vite 서버를 띄우고 브라우저로 render.html을 열어 PNG 묶음을 받은 뒤 MP4로 묶는다.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createServer} from 'vite';
import {encodeSequence, launchBrowser, renderEnv} from '../../tools/lib.mjs';

process.env.VITE_CJS_IGNORE_WARNING = 'true'; // 플러그인이 CJS로 vite를 불러 생기는 안내 문구를 끈다
const here = path.dirname(fileURLToPath(import.meta.url));
const s = renderEnv();
const outDir = path.join(here, 'output');
const framesDir = path.join(outDir, 'project');
fs.rmSync(framesDir, {recursive: true, force: true});

const server = await createServer({root: here, configFile: path.join(here, 'vite.config.ts'), logLevel: 'warn', server: {port: 0, host: '127.0.0.1', open: false}});
await server.listen();
const {port} = server.httpServer.address();
const url = `http://127.0.0.1:${port}/render.html?w=${s.width}&h=${s.height}&fps=${s.fps}`;

let browser;
let exitCode = 0;
try {
  browser = await launchBrowser({width: 800, height: 600});
  const page = await browser.newPage();
  page.on('pageerror', e => console.error('  [브라우저 오류]', e.message));
  page.on('console', m => { if (m.type() === 'error' && !/404/.test(m.text())) console.error('  [브라우저]', m.text()); });
  await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 120000});

  const total = Math.round(s.duration * s.fps);
  const started = Date.now();
  let last = -1;
  for (;;) {
    // Vite가 의존 패키지를 처음 묶을 때 페이지를 한 번 새로 고칠 수 있으므로 그동안의 오류는 넘긴다.
    const st = await page.evaluate(() => window.__cv ?? null).catch(() => null);
    if (st?.state === 'done') break;
    if (st?.state === 'error') throw new Error(st.error || '렌더 실패');
    if (st && st.frame !== last && st.frame % Math.max(1, Math.round(total / 10)) === 0) {
      console.log(`  프레임 ${st.frame}/${total}`);
      last = st.frame;
    }
    if (Date.now() - started > 30 * 60 * 1000) throw new Error('30분이 지나도 끝나지 않아 중단했습니다.');
    await new Promise(r => setTimeout(r, 200));
  }
  const frames = fs.existsSync(framesDir) ? fs.readdirSync(framesDir).filter(f => f.endsWith('.png')).sort() : [];
  if (!frames.length) throw new Error('프레임이 한 장도 저장되지 않았습니다.');
  const first = Number(path.parse(frames[0]).name);
  console.log(`  프레임 ${frames.length}장 → MP4 인코딩`);
  await encodeSequence({pattern: path.join(framesDir, '%06d.png'), fps: s.fps, out: s.out, startNumber: first});
  if (!process.env.CV_KEEP_FRAMES) fs.rmSync(outDir, {recursive: true, force: true});
} catch (e) {
  console.error(`  Motion Canvas 렌더 오류: ${e.message}`);
  exitCode = 1;
} finally {
  await browser?.close().catch(() => {});
  await server.close();
}
process.exit(exitCode);
