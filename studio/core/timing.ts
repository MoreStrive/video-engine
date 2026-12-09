export type Word = { word: string; start: number; end: number };

export const secToFrames = (sec: number, fps: number): number => Math.round(sec * fps);

/** Music bed levels: `low` while speech is near, `high` otherwise. Times in seconds. */
export const DUCK = { low: 0.12, high: 0.35, pad: 0.25, ramp: 0.3 } as const;

export function musicVolumeAt(t: number, words: Word[]): number {
  let distance = Infinity;
  for (const w of words) {
    const start = w.start - DUCK.pad;
    const end = w.end + DUCK.pad;
    if (t >= start && t <= end) return DUCK.low;
    distance = Math.min(distance, t < start ? start - t : t - end);
  }
  if (distance >= DUCK.ramp) return DUCK.high;
  return DUCK.low + (DUCK.high - DUCK.low) * (distance / DUCK.ramp);
}
