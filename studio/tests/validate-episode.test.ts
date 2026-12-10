import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { checkEpisodeFile } from '../scripts/validate-episode';

const sample = JSON.parse(
  fs.readFileSync(path.join(__dirname, '..', 'fixtures', 'sample-1min', 'episode.json'), 'utf8'),
);

function write(spec: unknown): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'validate-'));
  const file = path.join(dir, 'episode.json');
  fs.writeFileSync(file, JSON.stringify(spec));
  return file;
}

describe('checkEpisodeFile', () => {
  it('accepts the sample episode', () => {
    expect(checkEpisodeFile(write(sample))).toEqual([]);
  });

  it('reports unknown components with the scene id', () => {
    const bad = structuredClone(sample);
    bad.scenes[1].layers[0].component = 'Nope';
    const errors = checkEpisodeFile(write(bad));
    expect(errors.some((e) => e.includes(`scene ${bad.scenes[1].id}`) && e.includes('Nope'))).toBe(true);
  });

  it('reports schema errors with their path', () => {
    const bad = structuredClone(sample);
    bad.scenes[2].start = 999;
    const errors = checkEpisodeFile(write(bad));
    expect(errors.some((e) => e.startsWith('scenes.2'))).toBe(true);
  });

  it('reports unreadable files', () => {
    expect(checkEpisodeFile(path.join(os.tmpdir(), 'missing-episode.json'))[0]).toMatch(/cannot read/);
  });
});
