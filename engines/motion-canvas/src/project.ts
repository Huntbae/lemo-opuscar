import {makeProject} from '@motion-canvas/core';
import {CV, loadFont} from './cv';

// src/scenes 폴더의 장면 가운데 cv 명령이 고른 것 하나만 불러온다.
const loaders = import.meta.glob('./scenes/*.tsx', {query: '?scene', import: 'default'});
const key = `./scenes/${CV.scene}.tsx`;
if (!loaders[key]) {
  throw new Error(`장면을 찾지 못했습니다: ${key}`);
}
await loadFont();
const scene = (await loaders[key]()) as any;

export default makeProject({
  scenes: [scene],
});
