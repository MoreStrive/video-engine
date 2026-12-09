import { loadFont } from '@remotion/fonts';
import { staticFile } from 'remotion';
import { tokens } from './tokens';

let started = false;

/** Call once from Root (browser only): Node scripts must not load fonts. */
export function loadPackFonts(): void {
  if (started) return;
  started = true;
  for (const weight of ['400', '700', '900'] as const) {
    void loadFont({ family: tokens.font.family, url: staticFile(`pack/fonts/inter-${weight}.woff2`), weight });
  }
}
