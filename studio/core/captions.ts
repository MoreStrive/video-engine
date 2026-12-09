import type { Word } from './timing';

const LINGER = 0.3;

export function groupCaptionLines(words: Word[], maxWords = 6, maxGap = 0.6): Word[][] {
  const lines: Word[][] = [];
  let current: Word[] = [];
  for (const w of words) {
    const prev = current[current.length - 1];
    if (current.length >= maxWords || (prev && w.start - prev.end > maxGap)) {
      lines.push(current);
      current = [];
    }
    current.push(w);
  }
  if (current.length) lines.push(current);
  return lines;
}

export function captionLineAt(words: Word[], t: number): { words: Word[]; activeIndex: number } | null {
  // Pick the last line whose first word has started, so a continuous-speech
  // break switches over as soon as the next line begins (no stale line lingering).
  let line: Word[] | null = null;
  for (const candidate of groupCaptionLines(words)) {
    if (candidate[0].start > t) break;
    line = candidate;
  }
  if (!line) return null;
  if (t > line[line.length - 1].end + LINGER) return null;
  let activeIndex = 0;
  line.forEach((w, i) => {
    if (w.start <= t) activeIndex = i;
  });
  return { words: line, activeIndex };
}

export function sampleWords(text: string): Word[] {
  return text
    .split(/\s+/)
    .filter(Boolean)
    .map((word, i) => ({ word, start: Math.round(i * 0.3 * 1000) / 1000, end: Math.round((i * 0.3 + 0.25) * 1000) / 1000 }));
}
