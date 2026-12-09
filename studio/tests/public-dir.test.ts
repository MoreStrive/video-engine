import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { assertSafeMediaPath, preparePublicDir } from '../scripts/lib/public-dir';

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

describe('assertSafeMediaPath', () => {
  it.each(['narration.wav', 'audio/music.mp3'])('accepts %s', (p) => {
    expect(() => assertSafeMediaPath(p)).not.toThrow();
  });
  it.each(['../x.wav', 'a/../../x.wav', 'C:\\x.wav', 'C:x.wav', '/etc/x', 'a&b.wav', 'a"b.wav', 'a%b.wav', ''])(
    'rejects %j',
    (p) => {
      expect(() => assertSafeMediaPath(p)).toThrow(/relative/);
    },
  );
});
