import type { Scene } from './schema/episode';
import { secToFrames, type Word } from './timing';

export type PlannedScene = {
  scene: Scene;
  from: number;
  durationInFrames: number;
  transitionIn: { kind: 'fade' | 'slide'; frames: number } | null;
};

/**
 * Converts scenes to TransitionSeries sequences. A transition overlaps two
 * sequences, so the previous sequence is extended by the transition length:
 * every scene still starts on its own frame and the total stays equal to the audio.
 */
export function planSequences(scenes: Scene[], fps: number, maxTransition = 12): PlannedScene[] {
  const bounds = scenes.map((s) => [secToFrames(s.start, fps), secToFrames(s.end, fps)] as const);
  const base = bounds.map(([a, b]) => b - a);
  base.forEach((d, i) => {
    if (d < 1) throw new Error(`scene ${scenes[i].id} is shorter than one frame`);
  });
  const plans: PlannedScene[] = scenes.map((scene, i) => ({
    scene,
    from: bounds[i][0],
    durationInFrames: base[i],
    transitionIn: null,
  }));
  for (let i = 1; i < scenes.length; i++) {
    const kind = scenes[i].transition;
    if (kind === 'cut') continue;
    const frames = Math.min(maxTransition, Math.floor(base[i - 1] / 2), Math.floor(base[i] / 2));
    if (frames < 4) continue;
    plans[i].transitionIn = { kind, frames };
    plans[i - 1].durationInFrames += frames;
  }
  return plans;
}

export function sliceScenes(scenes: Scene[], start: number, end: number): Scene[] {
  if (!(end > start)) throw new Error('range end must be greater than start');
  const EPS = 1e-6;
  const out = scenes
    .filter((s) => s.end > start + EPS && s.start < end - EPS)
    .map((s) => ({ ...s, start: Math.max(s.start, start) - start, end: Math.min(s.end, end) - start }));
  if (out.length === 0) throw new Error('range selects no scenes');
  out[0] = { ...out[0], transition: 'cut' };
  return out;
}

export function sliceWords(words: Word[], start: number, end: number): Word[] {
  return words
    .filter((w) => w.end > start && w.start < end)
    .map((w) => ({ word: w.word, start: Math.max(0, w.start - start), end: Math.min(end, w.end) - start }));
}
