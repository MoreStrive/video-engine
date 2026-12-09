import { PNG } from 'pngjs';
import { describe, expect, it } from 'vitest';
import { analyzePng, diffRatio } from '../scripts/lib/pixels';

const BG = '#F4EEE2';

function png(width: number, height: number, paint?: (x: number, y: number) => boolean): Buffer {
  const img = new PNG({ width, height });
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4;
      const on = paint?.(x, y) ?? false;
      img.data[i] = on ? 20 : 0xf4;
      img.data[i + 1] = on ? 20 : 0xee;
      img.data[i + 2] = on ? 20 : 0xe2;
      img.data[i + 3] = 255;
    }
  }
  return PNG.sync.write(img);
}

describe('analyzePng', () => {
  it('flags a blank frame', () => {
    const s = analyzePng(png(200, 100), BG);
    expect(s.lumaStd).toBeLessThan(1);
    expect(s.edgeRatio).toBe(0);
  });

  it('accepts content in the middle', () => {
    const s = analyzePng(png(200, 100, (x, y) => x > 60 && x < 140 && y > 30 && y < 70), BG);
    expect(s.lumaStd).toBeGreaterThan(4);
    expect(s.edgeRatio).toBe(0);
  });

  it('detects content touching the edge', () => {
    const s = analyzePng(png(200, 100, (x) => x < 10), BG);
    expect(s.edgeRatio).toBeGreaterThan(0.002);
  });
});

describe('diffRatio', () => {
  it('is 0 for identical images and positive otherwise', () => {
    const a = png(50, 50);
    expect(diffRatio(a, a)).toBe(0);
    expect(diffRatio(a, png(50, 50, (x) => x < 25))).toBeGreaterThan(0.4);
    expect(diffRatio(a, png(60, 50))).toBe(1);
  });
});
