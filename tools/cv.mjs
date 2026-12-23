#!/usr/bin/env node
// code-video-4way 통합 명령줄 도구
//   cv doctor | setup | render | all | compare | preview | new | font | skill
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  ROOT, ENGINES, PRESETS, IS_WIN, IS_MAC, IS_LINUX, PY_DIR, VENV_DIR,
  engineName, loadConfig, saveLocalConfig, which, versionOf, venvPython, findSystemPython,
  findFfmpeg, findChrome, findBlender, run, npmCmd, encodeSequence, muxAudio,
} from './lib.mjs';

const LABEL = { python: 'Python', mc: 'Motion Canvas', three: 'Three.js', blender: 'Blender' };
const SCENE_EXT = { python: '.py', mc: '.tsx', three: '.js', blender: '.py' };
const SCENE_DIR = {
  python: path.join(ROOT, 'engines', 'python', 'scenes'),
  mc: path.join(ROOT, 'engines', 'motion-canvas', 'src', 'scenes'),
  three: path.join(ROOT, 'engines', 'threejs', 'scenes'),
  blender: path.join(ROOT, 'engines', 'blender', 'scenes'),
};

function parseArgs(argv) {
  const pos = [];
  const opt = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const [k, v] = a.slice(2).split('=');
      if (v !== undefined) opt[k] = v;
      else if (i + 1 < argv.length && !argv[i + 1].startsWith('--') && !BOOL_FLAGS.has(k)) opt[k] = argv[++i];
      else opt[k] = true;
    } else pos.push(a);
  }
  return { pos, opt };
}
const BOOL_FLAGS = new Set(['draft', 'with-manim', 'force', 'help', 'keep-frames', 'clear', 'grid', 'join', 'keep-parts', 'real3d']);

function ok(s) { console.log(`  [OK]   ${s}`); }
function warn(s) { console.log(`  [주의] ${s}`); }
function bad(s) { console.log(`  [없음] ${s}`); }

// ------------------------------------------------------------------ doctor
function doctor() {
  const status = {};
  console.log('\n공통');
  const nodeMajor = Number(process.versions.node.split('.')[0]);
  nodeMajor >= 18 ? ok(`Node ${process.versions.node}`) : bad(`Node ${process.versions.node} (18 이상 필요)`);
  const ff = findFfmpeg();
  ff ? ok(`ffmpeg: ${ff}`) : bad('ffmpeg (설치 스크립트를 실행하거나 `cv setup --only python`으로 내장본 확보)');
  const cfg = loadConfig();
  if (cfg.font.path) fs.existsSync(cfg.font.path) ? ok(`글꼴: ${cfg.font.family || ''} ${cfg.font.path}`) : bad(`글꼴 파일 없음: ${cfg.font.path}`);
  else warn('글꼴 미지정 — 글자를 넣는 장면은 `cv font <파일>` 지정 후 사용 (샘플 장면은 글자 없음)');

  console.log('\n1. Python');
  const sysPy = findSystemPython();
  sysPy ? ok(`시스템 Python ${sysPy.version} (${sysPy.cmd})`) : bad('Python 3.10 이상');
  const vpy = venvPython();
  let pyDeps = false;
  if (vpy) {
    const r = spawnSync(vpy, ['-c', 'import PIL, numpy, matplotlib; print(PIL.__version__, numpy.__version__, matplotlib.__version__)'], { encoding: 'utf8' });
    pyDeps = r.status === 0;
    pyDeps ? ok(`가상환경 패키지 Pillow/numpy/matplotlib ${r.stdout.trim()}`) : bad('가상환경 패키지 (cv setup --only python)');
    const m = spawnSync(vpy, ['-c', 'import manim; print(manim.__version__)'], { encoding: 'utf8' });
    m.status === 0 ? ok(`Manim ${m.stdout.trim()} (선택)`) : warn('Manim 미설치 (선택 사항: cv setup --only python --with-manim)');
  } else bad('가상환경 engines/python/.venv (cv setup --only python)');
  status.python = Boolean(vpy && pyDeps && ff);

  const nm = (p) => fs.existsSync(path.join(ROOT, 'node_modules', p));
  const chrome = findChrome();
  const pptr = nm('puppeteer');
  const browserOk = pptr && (chrome || fs.existsSync(path.join(os.homedir(), '.cache', 'puppeteer')));

  console.log('\n2. Motion Canvas');
  nm('@motion-canvas/core') ? ok('@motion-canvas/core, 2d, ui, vite-plugin') : bad('npm 패키지 (cv setup --only mc)');
  pptr ? ok('puppeteer') : bad('puppeteer (cv setup)');
  chrome ? ok(`브라우저: ${chrome}`) : browserOk ? ok('브라우저: puppeteer 내장 Chrome') : bad('Chrome (설치하거나 `npx puppeteer browsers install chrome`)');
  status.mc = Boolean(nm('@motion-canvas/core') && browserOk && ff);

  console.log('\n3. Three.js');
  nm('three') ? ok('three') : bad('npm 패키지 (cv setup --only three)');
  status.three = Boolean(nm('three') && browserOk && ff);
  if (status.three) ok('브라우저·ffmpeg 공용 항목 충족');

  console.log('\n4. Blender');
  const bl = findBlender();
  if (bl) {
    const v = versionOf(bl, ['--version']);
    ok(`${v || 'Blender'}: ${bl}`);
  } else {
    bad(IS_MAC ? 'Blender (brew install --cask blender)' : IS_WIN ? 'Blender (winget install BlenderFoundation.Blender)' : 'Blender (blender.org 압축본을 ~/ 또는 /opt 에 풀거나 CV_BLENDER 지정)');
  }
  status.blender = Boolean(bl && ff);

  console.log('\n요약');
  for (const e of ENGINES) console.log(`  ${status[e] ? '사용 가능' : '준비 필요'}  ${LABEL[e]}`);
  console.log('');
  return status;
}

// ------------------------------------------------------------------ setup
async function setup(opt) {
  const only = opt.only ? String(opt.only).split(',').map(engineName) : ENGINES;
  if (only.includes('python')) {
    console.log('\n[Python] 가상환경과 패키지 설치');
    const sysPy = findSystemPython();
    if (!sysPy) throw new Error('Python 3.10 이상이 필요합니다. 설치 스크립트(install.sh / install.ps1)를 먼저 실행하십시오.');
    if (!venvPython()) await run(sysPy.cmd, ['-m', 'venv', VENV_DIR]);
    const py = venvPython();
    await run(py, ['-m', 'pip', 'install', '--quiet', '--upgrade', 'pip']);
    await run(py, ['-m', 'pip', 'install', '--quiet', '-r', path.join(PY_DIR, 'requirements.txt')]);
    if (opt['with-manim']) {
      console.log('[Python] Manim 설치(선택)');
      await run(py, ['-m', 'pip', 'install', '--quiet', '-r', path.join(PY_DIR, 'requirements-manim.txt')]);
    }
  }
  if (only.includes('mc') || only.includes('three')) {
    console.log('\n[Node] Motion Canvas · Three.js · puppeteer 설치');
    const env = { ...process.env };
    // 시스템 Chrome이 있으면 puppeteer용 브라우저(약 150MB)를 또 받지 않는다.
    if (findChrome() && !env.PUPPETEER_SKIP_DOWNLOAD) env.PUPPETEER_SKIP_DOWNLOAD = '1';
    await run(npmCmd(), ['install', '--no-audit', '--no-fund'], { cwd: ROOT, env, shell: IS_WIN });
  }
  if (only.includes('blender') && !findBlender()) {
    console.log('\n[Blender] 실행 파일을 찾지 못했습니다. Blender는 용량이 커서 setup이 자동으로 받지 않습니다.');
    console.log(IS_MAC ? '  brew install --cask blender' : IS_WIN ? '  winget install BlenderFoundation.Blender' : '  ./install.sh --blender-tarball   (blender.org 공식 압축본을 ~/opt 에 설치)');
  }
  doctor();
}

// ------------------------------------------------------------------ render
function resolveSettings(opt) {
  const cfg = loadConfig();
  let { width, height, fps, duration } = cfg;
  if (opt.preset) {
    const p = PRESETS[opt.preset];
    if (!p) throw new Error(`알 수 없는 preset: ${opt.preset} (${Object.keys(PRESETS).join(' | ')})`);
    ({ width, height } = p);
  }
  if (opt.size) {
    const m = /^(\d+)x(\d+)$/i.exec(opt.size);
    if (!m) throw new Error('--size 는 1280x720 형식으로 적습니다.');
    width = Number(m[1]); height = Number(m[2]);
  }
  if (opt.fps) fps = Number(opt.fps);
  if (opt.duration) duration = Number(opt.duration);
  if (opt.draft) { // 초안: 해상도 절반, 15fps
    width = Math.round(width / 4) * 2; height = Math.round(height / 4) * 2; fps = Math.min(fps, 15);
  }
  return { width, height, fps, duration, font: cfg.font };
}

function sceneFile(engine, scene) {
  return path.join(SCENE_DIR[engine], scene + SCENE_EXT[engine]);
}

async function render(engineArg, sceneArg, opt) {
  const engine = engineName(engineArg);
  const scene = sceneArg || 'paper_plane';
  if (!fs.existsSync(sceneFile(engine, scene))) {
    const have = fs.readdirSync(SCENE_DIR[engine]).filter((f) => f.endsWith(SCENE_EXT[engine]) && !f.startsWith('_')).map((f) => f.slice(0, -SCENE_EXT[engine].length));
    throw new Error(`${LABEL[engine]} 장면 '${scene}' 이(가) 없습니다. 있는 장면: ${have.join(', ') || '(없음)'}`);
  }
  const s = resolveSettings(opt);
  const out = path.resolve(opt.out || path.join(ROOT, 'out', engine, `${scene}${opt.draft ? '.draft' : ''}.mp4`));
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const ffmpeg = findFfmpeg();
  if (!ffmpeg) throw new Error('ffmpeg를 찾지 못했습니다. `cv doctor`로 확인하십시오.');
  const env = {
    ...process.env,
    CV_SCENE: scene, CV_WIDTH: String(s.width), CV_HEIGHT: String(s.height), CV_FPS: String(s.fps),
    CV_DURATION: String(s.duration), CV_OUT: out, CV_FFMPEG: ffmpeg, CV_DRAFT: opt.draft ? '1' : '',
    CV_FONT_PATH: s.font.path || '', CV_FONT_FAMILY: s.font.family || '',
    CV_FONT_BOLD_PATH: s.font.boldPath || '', CV_FONT_BOLD_FAMILY: s.font.boldFamily || '',
    CV_QUALITY: opt.quality || (opt.draft ? 'draft' : 'final'),
    CV_KEEP_FRAMES: opt['keep-frames'] ? '1' : '',
    CV_PLATES: typeof opt.plates === 'string' ? path.resolve(opt.plates) : '',
  };
  const t0 = Date.now();
  console.log(`\n[${LABEL[engine]}] ${scene}  ${s.width}x${s.height} @${s.fps}fps  ${s.duration}초${opt.draft ? '  (초안)' : ''}`);

  if (engine === 'python') {
    const py = venvPython();
    if (!py) throw new Error('파이썬 가상환경이 없습니다. `cv setup --only python`을 실행하십시오.');
    const penv = { ...env, PYTHONPATH: PY_DIR + path.delimiter + (process.env.PYTHONPATH || '') };
    const total = Math.max(1, Math.round(s.duration * s.fps));
    const jobs = Math.max(1, Math.round(Number(opt.jobs || 1)));
    const pad = (n) => String(n).padStart(7, '0');
    const partFile = (a, b) => `${out}.part-${pad(a)}-${pad(b)}.mp4`;
    const listParts = () => fs.readdirSync(path.dirname(out)).filter((f) => f.startsWith(path.basename(out) + '.part-') && f.endsWith('.mp4')).sort().map((f) => path.join(path.dirname(out), f));
    if (!opt.frames && !opt.join && jobs === 1) {
      await run(py, [sceneFile(engine, scene)], { cwd: PY_DIR, env: penv });
    } else {
      // 긴 영상: 프레임 구간을 나눠 여러 프로세스로 동시에 렌더하고(--jobs), 조각을 이어 붙인다.
      //   --frames 시작:끝  이 구간의 조각만 만들고 멈춘다(여러 번에 나눠 돌릴 때)   --join  만들어 둔 조각을 이어 붙인다
      if (!opt.join) {
        let [a, b] = opt.frames ? String(opt.frames).split(':').map((v) => (v === '' ? NaN : Number(v))) : [0, total];
        a = Number.isFinite(a) ? Math.max(0, a) : 0;
        b = Number.isFinite(b) ? Math.min(total, b) : total;
        if (!opt.frames) for (const f of listParts()) fs.rmSync(f, { force: true });
        const n = Math.min(jobs, Math.max(1, b - a));
        const ranges = Array.from({ length: n }, (_, i) => [a + Math.floor(((b - a) * i) / n), a + Math.floor(((b - a) * (i + 1)) / n)]);
        console.log(`  프레임 ${a}~${b} / ${total}  (${n}개로 나눠 동시에 렌더)`);
        await Promise.all(ranges.map(([x, y]) => run(py, [sceneFile(engine, scene)], { cwd: PY_DIR, env: { ...penv, CV_FRAMES: `${x}:${y}`, CV_OUT: partFile(x, y) } })));
        if (opt.frames) {
          console.log(`  조각 렌더 완료 ${((Date.now() - t0) / 1000).toFixed(1)}초. 모든 구간을 만든 뒤 --join 으로 이어 붙이십시오.`);
          return null;
        }
      }
      const parts = listParts();
      let at = 0;
      for (const f of parts) {
        const m = /\.part-(\d+)-(\d+)\.mp4$/.exec(f);
        if (Number(m[1]) !== at) throw new Error(`조각이 이어지지 않습니다: 프레임 ${at}부터의 조각이 없습니다.`);
        at = Number(m[2]);
      }
      if (at !== total) throw new Error(`조각이 모자랍니다: 프레임 ${at}~${total} 구간을 --frames 로 더 렌더하십시오.`);
      const listFile = `${out}.parts.txt`;
      fs.writeFileSync(listFile, parts.map((f) => `file '${f.replace(/'/g, "'\\''")}'`).join('\n') + '\n');
      await run(ffmpeg, ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', listFile, '-c', 'copy', '-movflags', '+faststart', out]);
      fs.rmSync(listFile, { force: true });
      if (!opt['keep-parts']) for (const f of parts) fs.rmSync(f, { force: true });
    }
  } else if (engine === 'mc') {
    await run(process.execPath, [path.join(ROOT, 'engines', 'motion-canvas', 'render.mjs')], { cwd: path.join(ROOT, 'engines', 'motion-canvas'), env });
  } else if (engine === 'three') {
    await run(process.execPath, [path.join(ROOT, 'engines', 'threejs', 'render.mjs')], { cwd: path.join(ROOT, 'engines', 'threejs'), env });
  } else if (engine === 'blender') {
    const bl = findBlender();
    if (!bl) throw new Error('Blender 실행 파일을 찾지 못했습니다. `cv doctor`를 확인하십시오.');
    const frames = fs.mkdtempSync(path.join(os.tmpdir(), 'cv-blender-'));
    const args = ['--background', '--factory-startup', '--python-exit-code', '1', '--python', sceneFile(engine, scene), '--', '--frames-dir', frames];
    if (opt.engine) args.push('--engine', String(opt.engine));
    if (opt.samples) args.push('--samples', String(opt.samples));
    try {
      await run(bl, args, { cwd: path.join(ROOT, 'engines', 'blender'), env });
    } catch (e) {
      if (opt.engine) throw e;
      // 엔진을 지정하지 않았는데 실패하면(예: GPU 방식 EEVEE를 쓸 수 없는 환경) Cycles로 한 번 더 시도한다.
      console.log('  기본 엔진으로 렌더하지 못해 Cycles로 다시 시도합니다.');
      fs.rmSync(frames, { recursive: true, force: true });
      fs.mkdirSync(frames, { recursive: true });
      await run(bl, [...args, '--engine', 'cycles'], { cwd: path.join(ROOT, 'engines', 'blender'), env });
    }
    await encodeSequence({ pattern: path.join(frames, '%04d.png'), fps: s.fps, out, startNumber: 1 });
    if (!opt['keep-frames']) fs.rmSync(frames, { recursive: true, force: true });
    else console.log(`  프레임 보관: ${frames}`);
  }
  if (opt.audio) await muxAudio({ video: out, audio: path.resolve(String(opt.audio)), out });
  if (!fs.existsSync(out) || fs.statSync(out).size === 0) throw new Error(`출력 파일이 만들어지지 않았습니다: ${out}`);
  console.log(`  완료 ${((Date.now() - t0) / 1000).toFixed(1)}초 → ${path.relative(process.cwd(), out)}`);
  return out;
}

async function renderAll(sceneArg, opt) {
  // 무거운 작업을 겹치지 않도록 엔진을 차례로 하나씩 돌린다.
  const results = {};
  for (const e of ENGINES) {
    try { results[e] = await render(e, sceneArg, { ...opt, out: undefined }); }
    catch (err) { results[e] = null; console.log(`  실패: ${err.message}`); }
  }
  console.log('\n결과');
  for (const e of ENGINES) console.log(`  ${results[e] ? '완료' : '실패'}  ${LABEL[e]}${results[e] ? '  ' + path.relative(process.cwd(), results[e]) : ''}`);
  return results;
}

// ------------------------------------------------------------------ still
/** 지정한 시각의 한 장을 PNG로 뽑는다. 장면을 고친 뒤 눈으로 확인하는 가장 빠른 방법. */
async function still(engineArg, sceneArg, opt) {
  const engine = engineName(engineArg);
  const scene = sceneArg || 'paper_plane';
  if (!fs.existsSync(sceneFile(engine, scene))) throw new Error(`${LABEL[engine]} 장면 '${scene}' 이(가) 없습니다.`);
  const s = resolveSettings(opt);
  const t = Math.max(0, Math.min(s.duration, Number(opt.t ?? s.duration / 2)));
  const out = path.resolve(opt.out || path.join(ROOT, 'out', engine, `${scene}_t${t.toFixed(2)}.png`));
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const ffmpeg = findFfmpeg();
  const env = {
    ...process.env,
    CV_SCENE: scene, CV_WIDTH: String(s.width), CV_HEIGHT: String(s.height), CV_FPS: String(s.fps), CV_DURATION: String(s.duration),
    CV_OUT: out, CV_FFMPEG: ffmpeg || '', CV_STILL_T: String(t), CV_FONT_PATH: s.font.path || '', CV_FONT_FAMILY: s.font.family || '',
    CV_FONT_BOLD_PATH: s.font.boldPath || '', CV_FONT_BOLD_FAMILY: s.font.boldFamily || '',
    CV_QUALITY: opt.quality || (opt.draft ? 'draft' : 'final'),
  };
  if (engine === 'python') {
    const py = venvPython();
    if (!py) throw new Error('파이썬 가상환경이 없습니다. `cv setup --only python`을 실행하십시오.');
    await run(py, [sceneFile(engine, scene)], { cwd: PY_DIR, env: { ...env, PYTHONPATH: PY_DIR + path.delimiter + (process.env.PYTHONPATH || '') } });
  } else if (engine === 'three') {
    await run(process.execPath, [path.join(ROOT, 'engines', 'threejs', 'render.mjs')], { cwd: path.join(ROOT, 'engines', 'threejs'), env });
  } else if (engine === 'blender') {
    const bl = findBlender();
    if (!bl) throw new Error('Blender 실행 파일을 찾지 못했습니다. `cv doctor`를 확인하십시오.');
    const frames = fs.mkdtempSync(path.join(os.tmpdir(), 'cv-blender-'));
    const frame = Math.min(Math.round(s.duration * s.fps), Math.round(t * s.fps) + 1);
    const args = ['--background', '--factory-startup', '--python-exit-code', '1', '--python', sceneFile(engine, scene), '--', '--frames-dir', frames, '--still', String(frame)];
    if (opt.engine) args.push('--engine', String(opt.engine));
    if (opt.samples) args.push('--samples', String(opt.samples));
    const benv = { ...env }; delete benv.CV_STILL_T;
    await run(bl, args, { cwd: path.join(ROOT, 'engines', 'blender'), env: benv });
    fs.copyFileSync(path.join(frames, `${String(frame).padStart(4, '0')}.png`), out);
    fs.rmSync(frames, { recursive: true, force: true });
  } else {
    // Motion Canvas는 영상 전체를 렌더한 뒤 해당 시각의 장면을 잘라 낸다.
    const tmp = path.join(os.tmpdir(), `cv-mc-still-${process.pid}.mp4`);
    const menv = { ...env, CV_OUT: tmp }; delete menv.CV_STILL_T;
    await run(process.execPath, [path.join(ROOT, 'engines', 'motion-canvas', 'render.mjs')], { cwd: path.join(ROOT, 'engines', 'motion-canvas'), env: menv });
    await run(ffmpeg, ['-y', '-loglevel', 'error', '-ss', String(t), '-i', tmp, '-frames:v', '1', out]);
    fs.rmSync(tmp, { force: true });
  }
  if (!fs.existsSync(out)) throw new Error(`이미지가 만들어지지 않았습니다: ${out}`);
  console.log(`[${LABEL[engine]}] ${scene}  t=${t}초 → ${path.relative(process.cwd(), out)}`);
  return out;
}

// ------------------------------------------------------------------ promo
/**
 * 홍보영상 만들기: 내용 파일 하나로 네 엔진의 홍보영상을 차례로 만든다.
 *   1) 내용 파일 → 설계도(promo.spec.json)   2) 엔진별 그래픽 렌더   3) 현장 영상을 영상 창 자리에 얹기   4) 2x2 비교 영상
 */
async function promo(contentArg, opt) {
  if (!contentArg) throw new Error('사용법: cv promo <내용.json> [--only python,mc,three,blender] [--jobs 4] [--real3d] [--draft] [--preset 이름] [--out-dir 폴더]');
  const content = path.resolve(contentArg);
  if (!fs.existsSync(content)) throw new Error(`내용 파일이 없습니다: ${content}`);
  const cfg = loadConfig();
  if (!cfg.font.path || !fs.existsSync(cfg.font.path)) throw new Error('글꼴이 지정되지 않았습니다. 다른 글꼴로 대신 쓰지 않습니다. `cv font <파일>`로 먼저 지정하십시오.');
  const py = venvPython();
  if (!py) throw new Error('파이썬 가상환경이 없습니다. `cv setup --only python`을 실행하십시오.');
  const ffmpeg = findFfmpeg();
  const only = opt.only ? String(opt.only).split(',').map(engineName) : ENGINES;
  const base = path.basename(content).replace(/\.json$/i, '');
  const outDir = path.resolve(typeof opt['out-dir'] === 'string' ? opt['out-dir'] : path.join(path.dirname(content), 'out'));
  fs.mkdirSync(outDir, { recursive: true });
  if (!opt.fps) opt.fps = 24;
  const s0 = resolveSettings(opt);

  // 1) 설계도
  const specFiles = [
    path.join(SCENE_DIR.python, 'promo.spec.json'), path.join(SCENE_DIR.mc, 'promo.spec.json'),
    path.join(SCENE_DIR.three, 'promo.spec.json'), path.join(SCENE_DIR.blender, 'promo.spec.json'),
  ];
  const bargs = [path.join(ROOT, 'tools', 'promo_build.py'), content, '--font', cfg.font.path, '--aspect', String(s0.width / s0.height)];
  if (cfg.font.boldPath) bargs.push('--font-bold', cfg.font.boldPath);
  for (const f of specFiles) bargs.push('--out', f);
  console.log('\n[설계도] 내용 파일 → 화면 요소 목록');
  await run(py, bargs);
  const spec = JSON.parse(fs.readFileSync(specFiles[0], 'utf8'));
  if (spec.missing_glyphs.length) console.log(`  주의: 지정 글꼴에 없는 글자가 있습니다 → ${spec.missing_glyphs.join(' ')}`);
  for (const c of spec.clips) {
    c.path = path.resolve(path.dirname(content), c.file);
    if (!fs.existsSync(c.path)) throw new Error(`현장 영상 파일이 없습니다: ${c.path}`);
  }

  // 2-0) --real3d: Python 판의 3D 구간에 깔 실사풍 배경판을 Blender로 먼저 렌더한다(이미 만든 프레임은 건너뛴다).
  //        --plates <폴더> 를 주면 그 폴더의 배경판을 그대로 쓴다.
  if (opt.real3d && typeof opt.plates !== 'string') {
    const bl = findBlender();
    if (!bl) throw new Error('--real3d 에는 Blender가 필요합니다. `cv doctor`로 확인하십시오.');
    const plates = path.join(ROOT, 'out', 'plates', base);
    fs.mkdirSync(plates, { recursive: true });
    console.log('\n[Blender] 실사풍 배경판 (3D가 보이는 프레임만)');
    const benv = { ...process.env, CV_WIDTH: String(s0.width), CV_HEIGHT: String(s0.height), CV_FPS: String(s0.fps), CV_DURATION: String(spec.duration),
      CV_QUALITY: opt.draft ? 'draft' : 'final', CV_PROMO_SPEC: specFiles[3], CV_FRAMES: typeof opt.frames === 'string' ? opt.frames : '' };
    const bargs2 = ['--background', '--factory-startup', '--python-exit-code', '1', '--python', path.join(SCENE_DIR.blender, 'promo_line.py'), '--', '--frames-dir', plates];
    if (opt.samples) bargs2.push('--samples', String(opt.samples));
    if (opt.engine) bargs2.push('--engine', String(opt.engine));
    await run(bl, bargs2, { cwd: path.join(ROOT, 'engines', 'blender'), env: benv });
    opt = { ...opt, plates };
  }

  // 2) 엔진별 렌더 → 3) 현장 영상 얹기 (엔진은 차례로 하나씩)
  const results = {};
  for (const e of only) {
    try {
      const raw = await render(e, 'promo', { ...opt, duration: spec.duration, out: path.join(ROOT, 'out', e, `promo_${base}${opt.draft ? '.draft' : ''}.mp4`), audio: undefined });
      if (raw === null) { results[e] = 'partial'; continue; } // --frames 로 일부 구간만 렌더한 경우
      const s = resolveSettings({ ...opt, duration: spec.duration });
      const final = path.join(outDir, `${base}_${e}${opt.draft ? '_초안' : ''}.mp4`);
      const even = (v) => Math.round(v / 2) * 2;
      const inputs = ['-i', raw];
      const chains = [];
      let last = '0:v';
      spec.clips.forEach((c, i) => {
        inputs.push('-ss', String(c.start), '-t', String(c.dur), '-i', c.path);
        const w = even(c.w * s.width), h = even(c.h * s.height), x = Math.round(c.x * s.width), y = Math.round(c.y * s.height);
        const fd = Math.min(0.25, c.dur / 4);
        const cr = Array.isArray(c.crop) && c.crop.length === 4 ? `crop=iw*${c.crop[2]}:ih*${c.crop[3]}:iw*${c.crop[0]}:ih*${c.crop[1]},` : ''; // 원본에 박힌 자막·표식을 피해 일부만 쓸 때
        chains.push(`[${i + 1}:v]fps=${s.fps},${cr}scale=${w}:${h}:force_original_aspect_ratio=increase,crop=${w}:${h},format=yuva420p,fade=t=in:st=0:d=${fd}:alpha=1,fade=t=out:st=${(c.dur - fd).toFixed(3)}:d=${fd}:alpha=1,setpts=PTS-STARTPTS+${c.t0}/TB[c${i}]`);
        chains.push(`[${last}][c${i}]overlay=${x}:${y}:enable='between(t,${c.t0},${(c.t0 + c.dur).toFixed(3)})':eof_action=pass[o${i}]`);
        last = `o${i}`;
      });
      if (spec.clips.length) {
        await run(ffmpeg, ['-y', '-loglevel', 'error', ...inputs, '-filter_complex', chains.join(';'), '-map', `[${last}]`, '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', final]);
      } else fs.copyFileSync(raw, final);
      console.log(`  현장 영상 ${spec.clips.length}개 구간 합성 → ${final}`);
      results[e] = final;
    } catch (err) {
      results[e] = null;
      console.log(`  실패(${LABEL[e]}): ${err.message}`);
    }
  }

  // 4) 네 엔진이 모두 되면 2x2 비교 영상
  const done = ENGINES.filter((e) => results[e] && results[e] !== 'partial');
  if (done.length === 4) {
    const grid = path.join(outDir, `${base}_4방식_비교${opt.draft ? '_초안' : ''}.mp4`);
    const cw = 960, ch = 540;
    const parts = ENGINES.map((e, i) => `[${i}:v]scale=${cw - 4}:${ch - 4}:force_original_aspect_ratio=decrease,pad=${cw}:${ch}:(ow-iw)/2:(oh-ih)/2:white[v${i}]`);
    await run(ffmpeg, ['-y', '-loglevel', 'error', ...ENGINES.flatMap((e) => ['-i', results[e]]), '-filter_complex', `${parts.join(';')};[v0][v1][v2][v3]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0:shortest=1[v]`, '-map', '[v]', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', grid]);
    results.grid = grid;
  }
  console.log(`\n홍보영상 결과 (${spec.duration}초)`);
  for (const e of only) console.log(`  ${results[e] === 'partial' ? '조각' : results[e] ? '완료' : '실패'}  ${LABEL[e]}${results[e] && results[e] !== 'partial' ? '  ' + results[e] : ''}`);
  if (results.grid) console.log(`  비교  ${results.grid}`);
  if (only.some((e) => !results[e])) process.exitCode = 1;
  return results;
}

// ------------------------------------------------------------------ caption
/** 영상 아래쪽 가운데에 자막 띠를 얹는다. 글꼴은 `cv font`로 지정한 것(또는 --font 로 준 파일)만 쓴다. */
async function caption(video, opt) {
  if (!video || typeof opt.text !== 'string') throw new Error('사용법: cv caption <영상> --text "제목" [--sub "설명"] [--out 파일] [--font 파일] [--font-bold 파일]');
  const src = path.resolve(video);
  if (!fs.existsSync(src)) throw new Error(`영상이 없습니다: ${src}`);
  const py = venvPython();
  if (!py) throw new Error('자막에는 파이썬 가상환경이 필요합니다. `cv setup --only python`을 먼저 실행하십시오.');
  const font = typeof opt.font === 'string' ? path.resolve(opt.font) : loadConfig().font.path;
  if (!font || !fs.existsSync(font)) throw new Error('글꼴이 지정되지 않았습니다. 다른 글꼴로 대신 쓰지 않습니다. `cv font <파일>` 또는 --font <파일> 로 지정하십시오.');
  const ffmpeg = findFfmpeg();
  const info = spawnSync(ffmpeg, ['-hide_banner', '-i', src], { encoding: 'utf8' }).stderr || '';
  const m = /Video:.*?[, ](\d{2,5})x(\d{2,5})/.exec(info);
  if (!m) throw new Error('영상 크기를 읽지 못했습니다.');
  const H = Number(m[2]);
  const png = path.join(os.tmpdir(), `cv-caption-${process.pid}.png`);
  const args = [path.join(ROOT, 'tools', 'caption.py'), '--height', String(H), '--text', opt.text, '--font', font, '--out', png];
  if (typeof opt.sub === 'string') args.push('--sub', opt.sub);
  if (typeof opt['font-bold'] === 'string') args.push('--font-bold', path.resolve(opt['font-bold']));
  await run(py, args);
  const out = path.resolve(typeof opt.out === 'string' ? opt.out : src);
  const tmp = out + '.cap.mp4';
  // 아래에서 화면 높이의 6%만큼 띄워 가운데에 놓는다. 오디오가 있으면 그대로 둔다.
  await run(ffmpeg, ['-y', '-loglevel', 'error', '-i', src, '-i', png, '-filter_complex', `[0:v][1:v]overlay=(W-w)/2:H-h-H*0.06[v]`, '-map', '[v]', '-map', '0:a?', '-c:a', 'copy', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', tmp]);
  fs.renameSync(tmp, out);
  fs.rmSync(png, { force: true });
  console.log(`자막 → ${path.relative(process.cwd(), out)}`);
  return out;
}

// ------------------------------------------------------------------ compare
async function compare(sceneArg, opt) {
  const scene = sceneArg || 'paper_plane';
  const suffix = opt.draft ? '.draft' : '';
  const inputs = ENGINES.map((e) => path.join(ROOT, 'out', e, `${scene}${suffix}.mp4`));
  const missing = inputs.filter((p) => !fs.existsSync(p));
  if (missing.length) throw new Error(`먼저 4개 엔진을 모두 렌더하십시오(cv all ${scene}). 없는 파일: ${missing.map((m) => path.relative(ROOT, m)).join(', ')}`);
  const ffmpeg = findFfmpeg();
  const out = path.resolve(opt.out || path.join(ROOT, 'out', `compare_${scene}${opt.grid ? '_grid' : ''}${suffix}.mp4`));
  const H = 720, W = 1280;
  let filter;
  if (opt.grid) {
    // 2x2: 네 영상을 통째로 줄여 나란히 놓는다(위 왼쪽부터 Python · Motion Canvas / Three.js · Blender).
    const parts = inputs.map((_, i) => `[${i}:v]scale=${W / 2 - 2}:${H / 2 - 2}:force_original_aspect_ratio=decrease,pad=${W / 2}:${H / 2}:(ow-iw)/2:(oh-ih)/2:white[v${i}]`);
    filter = `${parts.join(';')};[v0][v1][v2][v3]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0[v]`;
  } else {
    // 세로 띠 4개: 각 영상에서 자기 자리(왼쪽부터 1/4씩)만 잘라 붙인다. 한 장면이 엔진마다 어떻게 달라지는지 한눈에 보인다.
    const strip = W / 4;
    const parts = inputs.map((_, i) => `[${i}:v]scale=${W}:${H}:force_original_aspect_ratio=increase,crop=${W}:${H},crop=${strip - 2}:${H}:${strip * i + 1}:0,pad=${strip}:${H}:1:0:white[v${i}]`);
    filter = `${parts.join(';')};[v0][v1][v2][v3]hstack=inputs=4[v]`;
  }
  const args = ['-y', '-loglevel', 'error', ...inputs.flatMap((p) => ['-i', p]), '-filter_complex', filter, '-map', '[v]', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', out];
  await run(ffmpeg, args);
  console.log(`비교 영상 → ${path.relative(process.cwd(), out)}  (${opt.grid ? '위 왼쪽부터' : '왼쪽부터'} Python · Motion Canvas · Three.js · Blender)`);
}

// ------------------------------------------------------------------ preview
async function preview(engineArg, sceneArg) {
  const engine = engineName(engineArg);
  const env = { ...process.env, CV_SCENE: sceneArg || 'paper_plane', CV_PREVIEW: '1' };
  if (engine === 'mc') {
    await run(npmCmd(), ['run', 'dev', '--workspace', 'engines/motion-canvas'], { cwd: ROOT, env, shell: IS_WIN });
  } else if (engine === 'three') {
    await run(process.execPath, [path.join(ROOT, 'engines', 'threejs', 'render.mjs'), '--serve'], { cwd: path.join(ROOT, 'engines', 'threejs'), env });
  } else {
    throw new Error('실시간 미리보기는 mc(편집기)와 three(브라우저)만 지원합니다. python·blender는 `cv render <엔진> --draft`로 확인하십시오.');
  }
}

// ------------------------------------------------------------------ new
function newScene(engineArg, name, opt) {
  const engine = engineName(engineArg);
  if (!name || !/^[a-z][a-z0-9_]*$/.test(name)) throw new Error('장면 이름은 영문 소문자·숫자·밑줄만 씁니다. 예: cv new python intro_card');
  const src = path.join(SCENE_DIR[engine], '_template' + SCENE_EXT[engine]);
  const dst = sceneFile(engine, name);
  if (fs.existsSync(dst) && !opt.force) throw new Error(`이미 있습니다: ${path.relative(ROOT, dst)} (덮어쓰려면 --force)`);
  fs.copyFileSync(src, dst);
  console.log(`새 장면: ${path.relative(process.cwd(), dst)}\n렌더: cv render ${engine} ${name} --draft`);
}

// ------------------------------------------------------------------ font
/** 컴퓨터에 설치된 글꼴 가운데 이름이 맞는 것을 찾아 등록한다(파이썬 가상환경의 matplotlib 사용). */
function findFont(query) {
  const py = venvPython();
  if (!py) throw new Error('글꼴 찾기에는 파이썬 가상환경이 필요합니다. `cv setup --only python`을 먼저 실행하십시오.');
  const code = `
import sys, unicodedata, os
from matplotlib import font_manager as fm
from fontTools.ttLib import TTFont
def norm(s): return "".join(unicodedata.normalize("NFC", s).casefold().split())
q = norm(sys.argv[1])
dirs = [os.path.expanduser("~/Library/Fonts"), "/Library/Fonts", os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts")]
files = set(fm.findSystemFonts(fontpaths=None)) | set(fm.findSystemFonts(fontpaths=[d for d in dirs if os.path.isdir(d)]))
hits = []
for f in files:
    names = []
    try:
        font = TTFont(f, lazy=True, fontNumber=0)
        for rec in font["name"].names:          # 한글·영문 이름을 모두 본다
            if rec.nameID in (1, 4, 16):
                try: names.append(rec.toUnicode())
                except Exception: pass
        font.close()
    except Exception:
        continue
    for name in names:
        if q in norm(name):
            hits.append((0 if norm(name) == q else 1, 0 if f.lower().endswith(".ttf") else 1, len(name), len(os.path.basename(f)), name, f))
if hits:
    hits.sort()
    print(hits[0][4]); print(hits[0][5])
`;
  const r = spawnSync(py, ['-c', code, query], { encoding: 'utf8' });
  const [family, file] = (r.stdout || '').split(/\r?\n/).filter(Boolean);
  if (r.status !== 0 || !file) return null;
  return { family, file };
}

function font(file, opt) {
  if (typeof opt.find === 'string') {
    const hit = findFont(opt.find);
    if (!hit) { console.log(`이 컴퓨터에서 "${opt.find}" 글꼴을 찾지 못했습니다. 글꼴을 설치하거나 \`cv font <파일>\`로 직접 지정하십시오.`); process.exitCode = 2; return; }
    saveLocalConfig({ font: { path: hit.file, family: hit.family } });
    console.log(`글꼴 지정: ${hit.family}\n  ${hit.file}`);
    return;
  }
  if (opt.clear) { saveLocalConfig({ font: { path: null, family: null } }); console.log('글꼴 설정을 지웠습니다.'); return; }
  if (!file) {
    const f = loadConfig().font;
    console.log(f.path ? `현재 글꼴: ${f.family || '(이름 미지정)'}  ${f.path}` : '글꼴이 지정되어 있지 않습니다.  사용법: cv font <ttf/otf 경로> [--family "이름"]');
    return;
  }
  const abs = path.resolve(file);
  if (!fs.existsSync(abs)) throw new Error(`파일이 없습니다: ${abs}`);
  const family = typeof opt.family === 'string' ? opt.family : path.basename(abs).replace(/\.(ttf|otf|ttc|woff2?)$/i, '');
  saveLocalConfig({ font: { path: abs, family } });
  console.log(`글꼴 지정: ${family}\n  ${abs}\n(cv.config.local.json 에 저장 — 이 컴퓨터에만 적용되고 git에는 올라가지 않습니다)`);
}

// ------------------------------------------------------------------ skill
function skill(sub, opt) {
  const src = path.join(ROOT, 'skill', 'code-video-4way');
  if (sub === 'install') {
    const target = path.resolve(typeof opt.target === 'string' ? opt.target : path.join(os.homedir(), '.claude', 'skills'), 'code-video-4way');
    fs.rmSync(target, { recursive: true, force: true });
    fs.cpSync(src, target, { recursive: true });
    // 스킬이 이 킷의 위치를 알 수 있도록 경로를 남긴다.
    fs.writeFileSync(path.join(target, 'KIT_PATH'), ROOT + '\n');
    console.log(`스킬 설치: ${target}\n킷 위치 기록: ${ROOT}`);
  } else if (sub === 'path') {
    console.log(src);
  } else {
    console.log('사용법: cv skill install [--target <skills 폴더>]   (기본: ~/.claude/skills)');
  }
}

// ------------------------------------------------------------------ main
const HELP = `code-video-4way — 코드로 영상을 만드는 4가지 방식(Python · Motion Canvas · Three.js · Blender)

  cv doctor                         엔진별 준비 상태 점검
  cv setup [--only python,mc,three,blender] [--with-manim]
                                    파이썬 가상환경·npm 패키지 설치
  cv render <엔진> [장면] [옵션]    영상 1편 렌더  (엔진: python | mc | three | blender)
  cv still <엔진> [장면] --t 2.5   그 시각의 한 장만 PNG로 (확인용, 가장 빠름)
  cv all [장면] [옵션]              4개 엔진을 차례로 렌더
  cv compare [장면] [--draft] [--grid]  비교 영상 (세로 띠 4개, --grid 는 2x2)
  cv promo <내용.json> [--only 엔진들] [--draft]   홍보영상: 내용 파일 하나로 네 엔진 영상 + 현장 영상 합성
  cv caption <영상> --text "제목" [--sub "설명"]   영상 아래에 자막 띠 얹기
  cv preview <mc|three> [장면]      실시간 미리보기
  cv new <엔진> <이름>              템플릿에서 새 장면 만들기
  cv font [파일] [--family 이름]    글자용 글꼴 지정(이 컴퓨터에만 저장) / --clear
  cv font --find "글꼴 이름"        설치된 글꼴에서 이름으로 찾아 지정
  cv skill install [--target 폴더]  Claude 스킬로 설치

렌더 옵션
  --draft               초안(해상도 절반, 15fps, 저품질)
  --preset <이름>       hd(1280x720) | landscape(1920x1080) | shorts(1080x1920) | square(1080x1080)
  --size 1280x720       해상도 직접 지정      --fps 30      --duration 5
  --out <파일>          출력 경로 (기본: out/<엔진>/<장면>.mp4)
  --audio <파일>        오디오 얹기
  --engine eevee|cycles Blender 렌더 엔진 (기본 auto)   --samples N   --keep-frames
`;

async function main() {
  const [cmd, ...rest] = process.argv.slice(2);
  const { pos, opt } = parseArgs(rest);
  switch (cmd) {
    case 'doctor': doctor(); break;
    case 'setup': await setup(opt); break;
    case 'render': if (!pos[0]) throw new Error('사용법: cv render <엔진> [장면]'); await render(pos[0], pos[1], opt); break;
    case 'still': if (!pos[0]) throw new Error('사용법: cv still <엔진> [장면] --t 초'); await still(pos[0], pos[1], opt); break;
    case 'all': { const r = await renderAll(pos[0], opt); if (Object.values(r).some((v) => !v)) process.exitCode = 1; break; }
    case 'promo': await promo(pos[0], opt); break;
    case 'caption': await caption(pos[0], opt); break;
    case 'compare': await compare(pos[0], opt); break;
    case 'preview': await preview(pos[0], pos[1]); break;
    case 'new': newScene(pos[0], pos[1], opt); break;
    case 'font': font(pos[0], opt); break;
    case 'skill': skill(pos[0], opt); break;
    default: console.log(HELP);
  }
}
main().catch((e) => { console.error(`\n오류: ${e.message}`); process.exit(1); });
