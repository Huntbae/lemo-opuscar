// cv 명령이 넘겨준 설정과 네 엔진 공용 색상
declare const __CV__: {scene: string; duration: number; fontFamily: string; fontBoldFamily: string; hasBold: boolean};

export const CV = __CV__;

export const palette = {
  skyTop: '#4f9be8',
  skyBottom: '#d6ecfa',
  cloud: '#ffffff',
  cloudShade: '#e3eefa',
  hillFar: '#8fcf7a',
  hillNear: '#57a84e',
  path: '#e9d9a6',
  plane: '#ffffff',
  planeShade: '#d9dee6',
  trail: '#f6c945',
  ink: '#2b2b33',
  sun: '#ffe38a',
};

/**
 * 글자에 쓸 글꼴 이름. `cv font <파일>`로 지정하지 않았으면 오류를 낸다(임의 대체 금지).
 * 사용 예: <Txt fontFamily={fontFamily()} text="제목" />
 */
export function fontFamily(bold = false): string {
  if (!CV.fontFamily) {
    throw new Error('글꼴이 지정되지 않았습니다. `cv font <ttf/otf 경로>`로 지정한 뒤 다시 렌더하십시오.');
  }
  // CSS에서는 숫자로 시작하거나 빈칸이 있는 글꼴 이름(예: 210 구름고딕 050)을 따옴표로 감싸야 한다.
  // 감싸지 않으면 브라우저가 이름을 무시하고 다른 글꼴로 바꿔 그린다.
  const name = bold ? CV.fontBoldFamily : CV.fontFamily;
  return `"${name.replace(/["\\]/g, '\\$&')}"`;
}

/** project.ts가 시작할 때 한 번 불러 글꼴을 브라우저에 등록한다. */
export async function loadFont(): Promise<void> {
  if (!CV.fontFamily) return;
  const face = new FontFace(CV.fontFamily, 'url(/__cv_font)');
  await face.load();
  document.fonts.add(face);
  if (CV.hasBold) {
    const bold = new FontFace(CV.fontBoldFamily, 'url(/__cv_font?bold)');
    await bold.load();
    document.fonts.add(bold);
  }
}
