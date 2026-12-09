import pixelmatch from 'pixelmatch';
import { PNG } from 'pngjs';

export const LIMITS = { blankStd: 4, edgeRatio: 0.002, diff: 0.005 } as const;

const hexToRgb = (hex: string): [number, number, number] => {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};

export function analyzePng(buf: Buffer, background: string, bandFraction = 0.015, tolerance = 24) {
  const img = PNG.sync.read(buf);
  const { width, height, data } = img;
  const [br, bg, bb] = hexToRgb(background);
  const band = Math.max(1, Math.round(bandFraction * Math.min(width, height)));
  let sum = 0;
  let sumSq = 0;
  let edgeTotal = 0;
  let edgeContent = 0;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4;
      const r = data[i];
      const g = data[i + 1];
      const b = data[i + 2];
      const luma = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      sum += luma;
      sumSq += luma * luma;
      if (x < band || y < band || x >= width - band || y >= height - band) {
        edgeTotal++;
        if (Math.max(Math.abs(r - br), Math.abs(g - bg), Math.abs(b - bb)) > tolerance) edgeContent++;
      }
    }
  }
  const n = width * height;
  const mean = sum / n;
  return { lumaStd: Math.sqrt(Math.max(0, sumSq / n - mean * mean)), edgeRatio: edgeTotal ? edgeContent / edgeTotal : 0 };
}

export function diffRatio(a: Buffer, b: Buffer): number {
  const A = PNG.sync.read(a);
  const B = PNG.sync.read(b);
  if (A.width !== B.width || A.height !== B.height) return 1;
  const changed = pixelmatch(A.data, B.data, null, A.width, A.height, { threshold: 0.1 });
  return changed / (A.width * A.height);
}
