import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { packAssetsDir } from './paths';

const FORBIDDEN_CHARS = /["%^&|<>]/;

/** Throws unless `rel` is a plain relative path that stays inside its folder and is safe to hand to a shell. */
export function assertSafeMediaPath(rel: string): void {
  const bad =
    typeof rel !== 'string' ||
    rel === '' ||
    path.isAbsolute(rel) ||
    path.win32.isAbsolute(rel) ||
    /^[a-zA-Z]:/.test(rel) ||
    rel.split(/[\\/]/).includes('..') ||
    FORBIDDEN_CHARS.test(rel);
  if (bad) {
    throw new Error(`Episode media path must be relative, inside the episode and free of " % ^ & | < > characters: ${rel}`);
  }
}

/**
 * Builds the folder Remotion serves as staticFile(): pack assets under `pack/`,
 * episode media under `episode/<relative path>`.
 */
export function preparePublicDir(opts: {
  style: string;
  episodeDir?: string;
  episodeFiles?: string[];
  outDir?: string;
}): string {
  for (const rel of opts.episodeFiles ?? []) {
    assertSafeMediaPath(rel);
    if (!opts.episodeDir || !fs.existsSync(path.join(opts.episodeDir, rel))) {
      throw new Error(`Missing episode media: ${path.join(opts.episodeDir ?? '', rel)}`);
    }
  }
  const out = opts.outDir ?? fs.mkdtempSync(path.join(os.tmpdir(), 'studio-public-'));
  fs.rmSync(out, { recursive: true, force: true });
  fs.mkdirSync(out, { recursive: true });
  fs.cpSync(packAssetsDir(opts.style), path.join(out, 'pack'), { recursive: true });
  for (const rel of opts.episodeFiles ?? []) {
    const dst = path.join(out, 'episode', rel);
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    fs.copyFileSync(path.join(opts.episodeDir!, rel), dst);
  }
  return out;
}
