import { describe, expect, it } from 'vitest';
import type { Scene } from '../core/schema/episode';
import { planSequences, sliceScenes, sliceWords } from '../core/sequences';

const scene = (id: string, start: number, end: number, transition: Scene['transition'] = 'cut'): Scene => ({
  id,
  start,
  end,
  transition,
  layers: [{ component: 'TitleCard', props: {} }],
});

describe('planSequences', () => {
  it('keeps cut scenes at their exact frames', () => {
    const plans = planSequences([scene('a', 0, 2), scene('b', 2, 5)], 30);
    expect(plans.map((p) => [p.from, p.durationInFrames, p.transitionIn])).toEqual([
      [0, 60, null],
      [60, 90, null],
    ]);
  });

  it('extends the previous scene by the transition length so total time is unchanged', () => {
    const plans = planSequences([scene('a', 0, 2), scene('b', 2, 5, 'fade')], 30, 12);
    expect(plans[0].durationInFrames).toBe(72);
    expect(plans[1]).toMatchObject({ from: 60, durationInFrames: 90, transitionIn: { kind: 'fade', frames: 12 } });
    const total = plans.reduce((s, p) => s + p.durationInFrames - (p.transitionIn?.frames ?? 0), 0);
    expect(total).toBe(150);
  });

  it('shortens transitions for very short scenes and skips tiny ones', () => {
    const plans = planSequences([scene('a', 0, 0.4), scene('b', 0.4, 5, 'slide')], 30, 12);
    expect(plans[1].transitionIn).toEqual({ kind: 'slide', frames: 6 });
    const tiny = planSequences([scene('a', 0, 0.1), scene('b', 0.1, 5, 'fade')], 30, 12);
    expect(tiny[1].transitionIn).toBeNull();
  });
});

describe('sliceScenes', () => {
  const scenes = [scene('a', 0, 4), scene('b', 4, 8, 'fade'), scene('c', 8, 12, 'fade')];

  it('keeps overlapping scenes, clips them and shifts to zero', () => {
    const out = sliceScenes(scenes, 5, 10);
    expect(out.map((s) => [s.id, s.start, s.end, s.transition])).toEqual([
      ['b', 0, 3, 'cut'],
      ['c', 3, 5, 'fade'],
    ]);
  });

  it('rejects an empty or inverted range', () => {
    expect(() => sliceScenes(scenes, 5, 5)).toThrow(/greater than start/);
    expect(() => sliceScenes(scenes, 20, 30)).toThrow(/no scenes/);
  });
});

describe('sliceWords', () => {
  it('keeps words that overlap the range, shifted to zero', () => {
    const words = [
      { word: 'a', start: 1, end: 1.5 },
      { word: 'b', start: 4.8, end: 5.3 },
      { word: 'c', start: 6, end: 6.4 },
      { word: 'd', start: 11, end: 11.5 },
    ];
    const out = sliceWords(words, 5, 10);
    expect(out.map((w) => w.word)).toEqual(['b', 'c']);
    expect(out[0].start).toBe(0);
    expect(out[0].end).toBeCloseTo(0.3);
    expect(out[1].start).toBeCloseTo(1);
  });
});
