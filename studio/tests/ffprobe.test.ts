import { describe, expect, it } from 'vitest';
import { parseProbeJson } from '../scripts/lib/ffprobe';

describe('parseProbeJson', () => {
  it('reads duration and the first video stream size', () => {
    const json = JSON.stringify({
      streams: [{ width: 1920, height: 1080 }, {}],
      format: { duration: '60.032000' },
    });
    expect(parseProbeJson(json)).toEqual({ duration: 60.032, width: 1920, height: 1080 });
  });

  it('handles audio-only files', () => {
    expect(parseProbeJson(JSON.stringify({ streams: [{}], format: { duration: '59.5' } }))).toEqual({ duration: 59.5 });
  });

  it('fails without a duration', () => {
    expect(() => parseProbeJson('{"format":{}}')).toThrow(/duration/);
  });
});
