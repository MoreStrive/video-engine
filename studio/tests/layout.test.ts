import { describe, expect, it } from 'vitest';
import { ASPECT_SIZE, makeLayout } from '../core/layout';

describe('makeLayout', () => {
  it('builds a 16:9 layout with 5% margins', () => {
    const l = makeLayout(1920, 1080);
    expect(l.aspect).toBe('16:9');
    expect(l.u).toBeCloseTo(10.8);
    expect(l.safe.x).toBeCloseTo(96);
    expect(l.safe.y).toBeCloseTo(54);
    expect(l.safe.w).toBeCloseTo(1728);
    expect(l.safe.h).toBeCloseTo(972);
  });

  it('builds a 9:16 layout that leaves room for the Shorts UI', () => {
    const l = makeLayout(1080, 1920);
    expect(l.aspect).toBe('9:16');
    expect(l.u).toBeCloseTo(10.8);
    expect(l.safe.x).toBeCloseTo(64.8);
    expect(l.safe.y).toBeCloseTo(230.4);
    expect(l.safe.w).toBeCloseTo(950.4);
    expect(l.safe.h).toBeCloseTo(1344);
  });

  it('exposes canonical sizes', () => {
    expect(ASPECT_SIZE['16:9']).toEqual({ width: 1920, height: 1080 });
    expect(ASPECT_SIZE['9:16']).toEqual({ width: 1080, height: 1920 });
  });
});
