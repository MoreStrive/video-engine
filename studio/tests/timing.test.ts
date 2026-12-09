import { describe, expect, it } from 'vitest';
import { DUCK, musicVolumeAt, secToFrames, type Word } from '../core/timing';

describe('secToFrames', () => {
  it('rounds to the nearest frame', () => {
    expect(secToFrames(1, 30)).toBe(30);
    expect(secToFrames(0.51, 30)).toBe(15);
    expect(secToFrames(0, 30)).toBe(0);
  });
});

describe('musicVolumeAt', () => {
  const words: Word[] = [{ word: 'hello', start: 2, end: 2.5 }];

  it('ducks while a word is spoken', () => {
    expect(musicVolumeAt(2.2, words)).toBe(DUCK.low);
  });

  it('ducks inside the padding around a word', () => {
    expect(musicVolumeAt(2 - DUCK.pad + 0.01, words)).toBe(DUCK.low);
    expect(musicVolumeAt(2.5 + DUCK.pad - 0.01, words)).toBe(DUCK.low);
  });

  it('is loud far from speech', () => {
    expect(musicVolumeAt(10, words)).toBe(DUCK.high);
    expect(musicVolumeAt(0, [])).toBe(DUCK.high);
  });

  it('ramps linearly between padding and ramp distance', () => {
    const t = 2.5 + DUCK.pad + DUCK.ramp / 2;
    expect(musicVolumeAt(t, words)).toBeCloseTo((DUCK.low + DUCK.high) / 2, 5);
  });
});
