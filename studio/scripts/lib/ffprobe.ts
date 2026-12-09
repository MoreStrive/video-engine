import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { STUDIO_ROOT } from './paths';

export type ProbeResult = { duration: number; width?: number; height?: number };

export function parseProbeJson(json: string): ProbeResult {
  const data = JSON.parse(json) as {
    streams?: { width?: number; height?: number }[];
    format?: { duration?: string };
  };
  const duration = Number(data.format?.duration);
  if (!Number.isFinite(duration)) throw new Error('ffprobe output has no duration');
  const video = data.streams?.find((s) => s.width && s.height);
  return video ? { duration, width: video.width, height: video.height } : { duration };
}

const require = createRequire(import.meta.url);

export function probe(file: string): ProbeResult {
  const cli = path.join(path.dirname(require.resolve('@remotion/cli/package.json')), 'remotion-cli.js');
  try {
    const out = execFileSync(
      process.execPath,
      [cli, 'ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=width,height', '-of', 'json', file],
      { cwd: STUDIO_ROOT, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] },
    );
    return parseProbeJson(out);
  } catch (e) {
    const err = e as { stderr?: string; message: string };
    throw new Error(`ffprobe failed for ${file}: ${err.stderr || err.message}`);
  }
}
