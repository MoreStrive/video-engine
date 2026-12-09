import { describe, expect, it } from 'vitest';
import { REMOTE_THRESHOLD_HOURS, benchReport, estimateHours } from '../scripts/bench';

describe('estimateHours', () => {
  it('scales render time linearly and adds one bundle', () => {
    expect(estimateHours({ concurrency: 4, bundleSeconds: 36, renderSeconds: 360 }, 20, 1)).toBeCloseTo(2.01, 2);
  });
});

describe('benchReport', () => {
  const rows = [
    { concurrency: 2, bundleSeconds: 30, renderSeconds: 900 },
    { concurrency: 4, bundleSeconds: 30, renderSeconds: 600 },
  ];

  it('picks the fastest setting and concludes local rendering is fine under the threshold', () => {
    const text = benchReport(rows, 'Test CPU x8', '2026-12-09');
    expect(text).toMatch(/\| 4 \|/);
    expect(text).toMatch(/Nhanh nhất: concurrency 4/);
    expect(text).toMatch(/render trên laptop được/);
  });

  it('recommends remote rendering above the threshold', () => {
    const slow = [{ concurrency: 4, bundleSeconds: 30, renderSeconds: (REMOTE_THRESHOLD_HOURS * 3600) / 20 + 60 }];
    expect(benchReport(slow, 'Slow CPU', '2026-12-09')).toMatch(/nên chuyển sang render từ xa/);
  });
});
