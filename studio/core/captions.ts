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
  for (const line of groupCaptionLines(words)) {
    const first = line[0];
    const last = line[line.length - 1];
    if (t >= first.start && t <= last.end + LINGER) {
      let activeIndex = 0;
      line.forEach((w, i) => {
        if (w.start <= t) activeIndex = i;
      });
      return { words: line, activeIndex };
    }
  }
  return null;
}

export function sampleWords(text: string): Word[] {
  return text
    .split(/\s+/)
    .filter(Boolean)
    .map((word, i) => ({ word, start: Math.round(i * 0.3 * 1000) / 1000, end: Math.round((i * 0.3 + 0.25) * 1000) / 1000 }));
}
