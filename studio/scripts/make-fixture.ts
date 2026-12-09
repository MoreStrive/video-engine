import fs from 'node:fs';
import path from 'node:path';
import type { Word } from '../core/timing';
import { STUDIO_ROOT } from './lib/paths';
import { encodeWav } from './lib/wav';

export const FIXTURE_DIR = path.join(STUDIO_ROOT, 'fixtures', 'sample-1min');
const RATE = 44100;
const DURATION = 60;

const SENTENCES = [
  'Every school bus in America is painted the same shade of yellow.',
  'That color has a name, and it has a history.',
  'In 1939 a meeting of educators agreed on one standard color.',
  'They called it National School Bus Chrome.',
  'It is easy to see in the early morning and late afternoon.',
  'Since then the rules around school buses have only grown.',
  'Drivers must stop when the red lights flash and the stop arm swings out.',
  'Some states hand out fines that can reach a thousand dollars.',
];

const r3 = (n: number) => Math.round(n * 1000) / 1000;

export function makeFixtureWords(): Word[] {
  const words: Word[] = [];
  let t = 0.3;
  for (let s = 0; ; s++) {
    for (const word of SENTENCES[s % SENTENCES.length].split(' ')) {
      const dur = 0.22 + 0.03 * Math.min(word.length, 8);
      if (t + dur > 59.6) return words;
      words.push({ word, start: r3(t), end: r3(t + dur) });
      t += dur + 0.06;
    }
    t += 0.45;
  }
}

function narration(): Float32Array {
  const out = new Float32Array(RATE * DURATION);
  let seed = 42;
  for (let i = 0; i < out.length; i++) {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    out[i] = ((seed / 0xffffffff) * 2 - 1) * 0.02;
  }
  return out;
}

function musicBed(): Float32Array {
  const seconds = 20;
  const out = new Float32Array(RATE * seconds);
  for (let i = 0; i < out.length; i++) {
    const t = i / RATE;
    out[i] = 0.05 * Math.sin(2 * Math.PI * 220 * t) + 0.03 * Math.sin(2 * Math.PI * 330 * t);
  }
  return out;
}

function main() {
  fs.mkdirSync(path.join(FIXTURE_DIR, 'voice'), { recursive: true });
  fs.mkdirSync(path.join(FIXTURE_DIR, 'music'), { recursive: true });
  fs.writeFileSync(path.join(FIXTURE_DIR, 'voice', 'narration.wav'), encodeWav(narration(), RATE));
  fs.writeFileSync(path.join(FIXTURE_DIR, 'music', 'bed.wav'), encodeWav(musicBed(), RATE));
  fs.writeFileSync(path.join(FIXTURE_DIR, 'voice', 'words.json'), JSON.stringify(makeFixtureWords(), null, 2) + '\n');
  console.log(`fixture written to ${path.relative(STUDIO_ROOT, FIXTURE_DIR)}`);
}

if (process.argv[1] && path.resolve(process.argv[1]).endsWith(path.join('scripts', 'make-fixture.ts'))) main();
