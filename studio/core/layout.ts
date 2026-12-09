export type Aspect = '16:9' | '9:16';
export type Rect = { x: number; y: number; w: number; h: number };
export type Layout = { width: number; height: number; aspect: Aspect; u: number; safe: Rect };

export const ASPECT_SIZE: Record<Aspect, { width: number; height: number }> = {
  '16:9': { width: 1920, height: 1080 },
  '9:16': { width: 1080, height: 1920 },
};

const MARGINS: Record<Aspect, { l: number; r: number; t: number; b: number }> = {
  '16:9': { l: 0.05, r: 0.05, t: 0.05, b: 0.05 },
  '9:16': { l: 0.06, r: 0.06, t: 0.12, b: 0.18 },
};

export function makeLayout(width: number, height: number): Layout {
  const aspect: Aspect = width >= height ? '16:9' : '9:16';
  const m = MARGINS[aspect];
  return {
    width,
    height,
    aspect,
    u: Math.min(width, height) / 100,
    safe: {
      x: width * m.l,
      y: height * m.t,
      w: width * (1 - m.l - m.r),
      h: height * (1 - m.t - m.b),
    },
  };
}
