import { describe, expect, it } from 'vitest';
import { captionLineAt, groupCaptionLines, sampleWords } from '../core/captions';

const w = (word: string, start: number) => ({ word, start, end: start + 0.25 });

describe('groupCaptionLines', () => {
  it('splits by max words and by long pauses', () => {
    const words = [w('a', 0), w('b', 0.3), w('c', 0.6), w('d', 2), w('e', 2.3)];
    expect(groupCaptionLines(words, 2, 0.6).map((l) => l.map((x) => x.word).join(''))).toEqual(['ab', 'c', 'de']);
  });
});

describe('captionLineAt', () => {
  const words = [w('one', 0), w('two', 0.3), w('three', 2)];

  it('returns the line and the active word', () => {
    expect(captionLineAt(words, 0.35)).toEqual({ words: [words[0], words[1]], activeIndex: 1 });
  });

  it('keeps a line on screen briefly after its last word', () => {
    expect(captionLineAt(words, 0.8)?.activeIndex).toBe(1);
  });

  it('returns null in silence', () => {
    expect(captionLineAt(words, 1.5)).toBeNull();
    expect(captionLineAt([], 1)).toBeNull();
  });
});

describe('sampleWords', () => {
  it('spaces words 0.3s apart', () => {
    expect(sampleWords('a b')).toEqual([
      { word: 'a', start: 0, end: 0.25 },
      { word: 'b', start: 0.3, end: 0.55 },
    ]);
  });
});

describe('captionLineAt with continuous speech', () => {
  it('switches to the next line as soon as its first word starts', () => {
    const words = Array.from({ length: 7 }, (_, i) => w(`x${i}`, i * 0.3));
    expect(captionLineAt(words, 1.85)).toEqual({ words: [words[6]], activeIndex: 0 });
  });
});
