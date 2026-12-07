import fs from 'node:fs';
import {defineConfig, type Plugin} from 'vite';
import motionCanvasPlugin from '@motion-canvas/vite-plugin';

// ESM 환경에서는 플러그인이 {default: fn} 꼴로 들어오는 경우가 있어 둘 다 받는다.
const motionCanvas = ((motionCanvasPlugin as any).default ?? motionCanvasPlugin) as typeof motionCanvasPlugin;

const env = process.env;

/** `cv font`로 지정한 글꼴 파일을 /__cv_font 주소로 내어 준다. */
function cvFont(): Plugin {
  return {
    name: 'cv-font',
    configureServer(server) {
      server.middlewares.use('/__cv_font', (req, res) => {
        // /__cv_font 는 본문 글꼴, /__cv_font?bold 는 굵은 글꼴
        const file = (req.url || '').includes('bold') ? env.CV_FONT_BOLD_PATH || env.CV_FONT_PATH : env.CV_FONT_PATH;
        if (!file || !fs.existsSync(file)) {
          res.statusCode = 404;
          res.end('font not configured');
          return;
        }
        res.setHeader('Content-Type', 'font/ttf');
        fs.createReadStream(file).pipe(res);
      });
    },
  };
}

export default defineConfig({
  plugins: [motionCanvas({project: ['./src/project.ts']}), cvFont()],
  define: {
    // cv 명령이 넘긴 값. 장면 코드에서 CV.scene, CV.duration 으로 읽는다.
    __CV__: JSON.stringify({
      scene: env.CV_SCENE || 'paper_plane',
      duration: Number(env.CV_DURATION || 5),
      fontFamily: env.CV_FONT_PATH ? env.CV_FONT_FAMILY || 'CVFont' : '',
      fontBoldFamily: env.CV_FONT_PATH ? (env.CV_FONT_BOLD_PATH ? env.CV_FONT_BOLD_FAMILY || 'CVFontBold' : env.CV_FONT_FAMILY || 'CVFont') : '',
      hasBold: Boolean(env.CV_FONT_BOLD_PATH),
    }),
  },
});
