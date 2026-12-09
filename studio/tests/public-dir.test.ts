import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { preparePublicDir } from '../scripts/lib/public-dir';

const made: string[] = [];
afterEach(() => made.splice(0).forEach((d) => fs.rmSync(d, { recursive: true, force: true })));

describe('preparePublicDir', () => {
  it('copies pack assets and the listed episode media', () => {
    const ep = fs.mkdtempSync(path.join(os.tmpdir(), 'ep-'));
    made.push(ep);
    fs.mkdirSync(path.join(ep, 'voice'));
    fs.writeFileSync(path.join(ep, 'voice', 'narration.wav'), 'x');
    const out = preparePublicDir({ style: 'flat-vector', episodeDir: ep, episodeFiles: ['voice/narration.wav'] });
    made.push(out);
    expect(fs.existsSync(path.join(out, 'pack', 'fluent', 'manifest.json'))).toBe(true);
    expect(fs.readFileSync(path.join(out, 'episode', 'voice', 'narration.wav'), 'utf8')).toBe('x');
  });

  it('refuses paths that escape the episode folder', () => {
    expect(() => preparePublicDir({ style: 'flat-vector', episodeDir: os.tmpdir(), episodeFiles: ['../x.wav'] })).toThrow(
      /inside the episode/,
    );
  });

  it('reports missing media', () => {
    expect(() =>
      preparePublicDir({ style: 'flat-vector', episodeDir: os.tmpdir(), episodeFiles: ['nope/missing.wav'] }),
    ).toThrow(/Missing episode media/);
  });
});
