import { describe, expect, it } from 'vitest';
import { encodeWav } from '../scripts/lib/wav';

describe('encodeWav', () => {
  it('writes a 16-bit mono PCM header and clamps samples', () => {
    const buf = encodeWav(new Float32Array([0, 1, -2]), 44100);
    expect(buf.length).toBe(44 + 6);
    expect(buf.toString('ascii', 0, 4)).toBe('RIFF');
    expect(buf.toString('ascii', 8, 12)).toBe('WAVE');
    expect(buf.readUInt32LE(24)).toBe(44100);
    expect(buf.readUInt16LE(34)).toBe(16);
    expect(buf.readInt16LE(44 + 2)).toBe(32767);
    expect(buf.readInt16LE(44 + 4)).toBe(-32767);
  });
});
