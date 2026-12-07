// 공용 유틸: 설정 읽기, 외부 프로그램 찾기, ffmpeg 인코딩
// 의존 패키지 없이 Node 18+ 기본 모듈만 사용한다.
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const IS_WIN = process.platform === 'win32';
export const IS_MAC = process.platform === 'darwin';
export const IS_LINUX = process.platform === 'linux';

export const ENGINES = ['python', 'mc', 'three', 'blender'];
const ALIASES = {
  python: 'python', py: 'python',
  mc: 'mc', 'motion-canvas': 'mc', motioncanvas: 'mc',
  three: 'three', threejs: 'three', 'three.js': 'three',
  blender: 'blender', bl: 'blender',
};
export function engineName(s) {
  const e = ALIASES[String(s || '').toLowerCase()];
  if (!e) throw new Error(`알 수 없는 엔진: ${s} (python | mc | three | blender 중 하나)`);
  return e;
}

export const PRESETS = {
  landscape: { width: 1920, height: 1080 },
  hd: { width: 1280, height: 720 },
  shorts: { width: 1080, height: 1920 },
  square: { width: 1080, height: 1080 },
};

function readJson(p) {
  try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch { return null; }
}

/** cv.config.json 위에 cv.config.local.json(개인 설정, git 제외)을 덮어쓴다. */
export function loadConfig() {
  const base = readJson(path.join(ROOT, 'cv.config.json')) || {};
  const local = readJson(path.join(ROOT, 'cv.config.local.json')) || {};
  const font = { path: null, family: null, boldPath: null, boldFamily: null, ...(base.font || {}), ...(local.font || {}) };
  // 굵은 글꼴을 따로 지정하지 않았으면 같은 폴더의 한 단계 굵은 파일(…050 → …070)을 찾아 쓴다.
  if (font.path && !font.boldPath) {
    const guess = font.path.replace(/050(\.[a-z0-9]+)$/i, '070$1');
    if (guess !== font.path && fs.existsSync(guess)) {
      font.boldPath = guess;
      font.boldFamily = (font.family || '').replace(/050$/, '070') || null;
    }
  }
  return { width: 1280, height: 720, fps: 30, duration: 5, ...base, ...local, font };
}
export function saveLocalConfig(patch) {
  const p = path.join(ROOT, 'cv.config.local.json');
  const cur = readJson(p) || {};
  const next = { ...cur, ...patch, font: { ...(cur.font || {}), ...(patch.font || {}) } };
  fs.writeFileSync(p, JSON.stringify(next, null, 2) + '\n');
  return next;
}

export function which(cmd) {
  const r = spawnSync(IS_WIN ? 'where' : 'which', [cmd], { encoding: 'utf8' });
  if (r.status !== 0) return null;
  const first = r.stdout.split(/\r?\n/).find(Boolean);
  return first ? first.trim() : null;
}
function firstExisting(list) {
  return list.find((p) => p && fs.existsSync(p)) || null;
}
export function versionOf(cmd, args = ['--version']) {
  const r = spawnSync(cmd, args, { encoding: 'utf8' });
  if (r.error || r.status !== 0) return null;
  return (r.stdout || r.stderr || '').split(/\r?\n/).find(Boolean)?.trim() || null;
}

// ---------- Python ----------
export const PY_DIR = path.join(ROOT, 'engines', 'python');
export const VENV_DIR = path.join(PY_DIR, '.venv');
export function venvPython() {
  const p = IS_WIN ? path.join(VENV_DIR, 'Scripts', 'python.exe') : path.join(VENV_DIR, 'bin', 'python');
  return fs.existsSync(p) ? p : null;
}
/** venv를 만들 때 쓸 시스템 파이썬(3.10 이상)을 찾는다. */
export function findSystemPython() {
  const cands = process.env.CV_PYTHON ? [process.env.CV_PYTHON] : IS_WIN ? ['python', 'py', 'python3'] : ['python3', 'python'];
  for (const c of cands) {
    const r = spawnSync(c, ['-c', 'import sys;print("%d.%d"%sys.version_info[:2]);sys.exit(0 if sys.version_info>=(3,10) else 1)'], { encoding: 'utf8' });
    if (!r.error && r.status === 0) return { cmd: c, version: r.stdout.trim() };
  }
  return null;
}

// ---------- ffmpeg ----------
let _ffmpeg;
/** 시스템 ffmpeg → 없으면 파이썬 venv의 imageio-ffmpeg 내장본 순으로 찾는다. */
export function findFfmpeg() {
  if (_ffmpeg !== undefined) return _ffmpeg;
  if (process.env.CV_FFMPEG && fs.existsSync(process.env.CV_FFMPEG)) return (_ffmpeg = process.env.CV_FFMPEG);
  const sys = which('ffmpeg');
  if (sys) return (_ffmpeg = sys);
  const py = venvPython();
  if (py) {
    const r = spawnSync(py, ['-c', 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())'], { encoding: 'utf8' });
    if (r.status === 0 && r.stdout.trim()) return (_ffmpeg = r.stdout.trim());
  }
  return (_ffmpeg = null);
}

// ---------- Chrome ----------
export function findChrome() {
  if (process.env.CV_CHROME && fs.existsSync(process.env.CV_CHROME)) return process.env.CV_CHROME;
  if (IS_MAC) {
    return firstExisting([
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      path.join(os.homedir(), 'Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
      '/Applications/Chromium.app/Contents/MacOS/Chromium',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    ]);
  }
  if (IS_WIN) {
    const pf = [process.env['PROGRAMFILES'], process.env['PROGRAMFILES(X86)'], process.env['LOCALAPPDATA']].filter(Boolean);
    return firstExisting([
      ...pf.map((d) => path.join(d, 'Google', 'Chrome', 'Application', 'chrome.exe')),
      ...pf.map((d) => path.join(d, 'Microsoft', 'Edge', 'Application', 'msedge.exe')),
    ]);
  }
  for (const c of ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser']) {
    const p = which(c);
    if (p) return p;
  }
  return null;
}

/** puppeteer로 브라우저를 띄운다. 시스템 Chrome 우선, 없으면 puppeteer가 내려받은 브라우저. */
export async function launchBrowser({ width = 1280, height = 720, webgl = false, gl: glOverride = '' } = {}) {
  let puppeteer;
  try {
    puppeteer = (await import('puppeteer')).default;
  } catch {
    throw new Error('puppeteer가 설치되어 있지 않습니다. 먼저 `cv setup`을 실행하십시오.');
  }
  const args = [`--window-size=${width},${height}`, '--hide-scrollbars', '--force-device-scale-factor=1', '--autoplay-policy=no-user-gesture-required'];
  const root = typeof process.getuid === 'function' && process.getuid() === 0;
  if (IS_LINUX && (root || process.env.CV_NO_SANDBOX)) args.push('--no-sandbox', '--disable-setuid-sandbox');
  if (webgl) {
    args.push('--ignore-gpu-blocklist');
    // GPU가 없는 리눅스(서버·클라우드)는 소프트웨어 렌더러를 쓴다. 맥·윈도우는 기본 GPU 경로.
    const gl = glOverride || process.env.CV_GL || (IS_LINUX ? 'swiftshader' : '');
    if (gl === 'swiftshader') args.push('--use-angle=swiftshader', '--enable-unsafe-swiftshader');
    else if (gl) args.push(`--use-angle=${gl}`);
  }
  if (process.env.CV_CHROME_ARGS) args.push(...process.env.CV_CHROME_ARGS.split(/\s+/).filter(Boolean));
  const executablePath = findChrome() || undefined;
  return puppeteer.launch({ headless: true, executablePath, args, defaultViewport: { width, height, deviceScaleFactor: 1 } });
}

// ---------- Blender ----------
export function findBlender() {
  if (process.env.CV_BLENDER && fs.existsSync(process.env.CV_BLENDER)) return process.env.CV_BLENDER;
  const inPath = which('blender');
  if (inPath) return inPath;
  if (IS_MAC) {
    return firstExisting([
      '/Applications/Blender.app/Contents/MacOS/Blender',
      path.join(os.homedir(), 'Applications/Blender.app/Contents/MacOS/Blender'),
    ]);
  }
  if (IS_WIN) {
    const base = path.join(process.env['PROGRAMFILES'] || 'C:\\Program Files', 'Blender Foundation');
    if (fs.existsSync(base)) {
      const dirs = fs.readdirSync(base).filter((d) => /^Blender/i.test(d)).sort().reverse();
      return firstExisting(dirs.map((d) => path.join(base, d, 'blender.exe')));
    }
    return null;
  }
  // 리눅스: 압축본을 ~/blender-* 또는 /opt/blender-* 에 푼 경우
  for (const base of [os.homedir(), '/opt', path.join(os.homedir(), 'opt')]) {
    if (!fs.existsSync(base)) continue;
    const dirs = fs.readdirSync(base).filter((d) => /^blender/i.test(d)).sort().reverse();
    const hit = firstExisting(dirs.map((d) => path.join(base, d, 'blender')));
    if (hit && fs.statSync(hit).isFile()) return hit;
  }
  return firstExisting(['/snap/bin/blender', '/var/lib/flatpak/exports/bin/org.blender.Blender']);
}

// ---------- 실행 ----------
export function run(cmd, args, opts = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(cmd, args, { stdio: 'inherit', ...opts });
    child.on('error', reject);
    child.on('exit', (code) => (code === 0 ? resolve() : reject(new Error(`${path.basename(cmd)} 종료 코드 ${code}`))));
  });
}
export function npmCmd() { return IS_WIN ? 'npm.cmd' : 'npm'; }

export const X264_ARGS = ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-preset', 'medium', '-movflags', '+faststart'];
// 홀수 해상도는 yuv420p로 인코딩할 수 없으므로 짝수로 맞춘다.
const EVEN = 'scale=trunc(iw/2)*2:trunc(ih/2)*2';

/** 번호가 붙은 이미지 묶음(예: dir/%06d.png)을 MP4로 묶는다. */
export async function encodeSequence({ pattern, fps, out, startNumber = 0 }) {
  const ffmpeg = findFfmpeg();
  if (!ffmpeg) throw new Error('ffmpeg를 찾지 못했습니다. `cv doctor`로 확인하십시오.');
  fs.mkdirSync(path.dirname(out), { recursive: true });
  await run(ffmpeg, ['-y', '-loglevel', 'error', '-framerate', String(fps), '-start_number', String(startNumber), '-i', pattern, '-vf', EVEN, ...X264_ARGS, out]);
}

/** 표준입력으로 PNG/JPEG 프레임을 받아 MP4로 만드는 ffmpeg 프로세스를 연다. */
export function openPipeEncoder({ fps, out }) {
  const ffmpeg = findFfmpeg();
  if (!ffmpeg) throw new Error('ffmpeg를 찾지 못했습니다. `cv doctor`로 확인하십시오.');
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const child = spawn(ffmpeg, ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-i', '-', '-vf', EVEN, ...X264_ARGS, out], { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((resolve, reject) => {
    child.on('error', reject);
    child.on('exit', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg 종료 코드 ${code}`))));
  });
  return {
    write: (buf) => new Promise((res, rej) => child.stdin.write(buf, (e) => (e ? rej(e) : res()))),
    close: async () => { child.stdin.end(); await done; },
  };
}

/** 영상에 오디오를 얹는다(길이는 짧은 쪽에 맞춤). */
export async function muxAudio({ video, audio, out }) {
  const ffmpeg = findFfmpeg();
  const tmp = out + '.mux.mp4';
  await run(ffmpeg, ['-y', '-loglevel', 'error', '-i', video, '-i', audio, '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', tmp]);
  fs.renameSync(tmp, out);
}

/** 렌더에 쓰는 환경 변수 묶음을 읽는다(엔진 스크립트 공용). */
export function renderEnv() {
  const e = process.env;
  return {
    scene: e.CV_SCENE || 'paper_plane',
    width: Number(e.CV_WIDTH || 1280),
    height: Number(e.CV_HEIGHT || 720),
    fps: Number(e.CV_FPS || 30),
    duration: Number(e.CV_DURATION || 5),
    out: e.CV_OUT || path.join(ROOT, 'out', 'out.mp4'),
    fontPath: e.CV_FONT_PATH || '',
    fontFamily: e.CV_FONT_FAMILY || '',
    fontBoldPath: e.CV_FONT_BOLD_PATH || '',
    fontBoldFamily: e.CV_FONT_BOLD_FAMILY || '',
  };
}
