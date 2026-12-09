import { spawnSync } from 'node:child_process';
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

export function probe(file: string): ProbeResult {
  const r = spawnSync(
    'npx',
    ['remotion', 'ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=width,height', '-of', 'json', `"${file}"`],
    { cwd: STUDIO_ROOT, encoding: 'utf8', shell: true },
  );
  if (r.status !== 0) throw new Error(`ffprobe failed for ${file}: ${r.stderr}`);
  return parseProbeJson(r.stdout);
}
