import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { REPO_ROOT, STUDIO_ROOT } from './lib/paths';
import { FIXTURE_DIR } from './make-fixture';
import { runRender } from './render';

export type BenchRow = { concurrency: number; bundleSeconds: number; renderSeconds: number };

export const REMOTE_THRESHOLD_HOURS = 4;
const SAMPLE_MINUTES = 1;
const TARGET_MINUTES = 20;

export function estimateHours(row: BenchRow, videoMinutes: number, sampleMinutes: number): number {
  return (row.bundleSeconds + row.renderSeconds * (videoMinutes / sampleMinutes)) / 3600;
}

export function benchReport(rows: BenchRow[], machine: string, date: string): string {
  const best = [...rows].sort((a, b) => a.renderSeconds - b.renderSeconds)[0];
  const hours = estimateHours(best, TARGET_MINUTES, SAMPLE_MINUTES);
  const frames = SAMPLE_MINUTES * 60 * 30;
  const table = rows
    .map(
      (r) =>
        `| ${r.concurrency} | ${r.bundleSeconds.toFixed(1)} | ${r.renderSeconds.toFixed(1)} | ${(frames / r.renderSeconds).toFixed(2)} | ${estimateHours(r, TARGET_MINUTES, SAMPLE_MINUTES).toFixed(2)} |`,
    )
    .join('\n');
  const verdict =
    hours > REMOTE_THRESHOLD_HOURS
      ? `Ước tính ${hours.toFixed(1)} giờ cho video ${TARGET_MINUTES} phút, vượt ngưỡng ${REMOTE_THRESHOLD_HOURS} giờ: nên chuyển sang render từ xa.`
      : `Ước tính ${hours.toFixed(1)} giờ cho video ${TARGET_MINUTES} phút, dưới ngưỡng ${REMOTE_THRESHOLD_HOURS} giờ: render trên laptop được.`;
  return `# Đo tốc độ render (${date})

Máy: ${machine}. Mẫu: \`studio/fixtures/sample-1min\` (60 giây, 1920×1080, 30 fps, H.264 CRF 20).

| concurrency | bundle (giây) | render (giây) | khung/giây | ước tính 20 phút (giờ) |
|---|---|---|---|---|
${table}

Nhanh nhất: concurrency ${best.concurrency}.

**Kết luận:** ${verdict}

Ghi chú: ước tính nhân tuyến tính thời gian render của 1 phút; cảnh nặng hơn (nhiều lớp, bản đồ) có thể chậm hơn.
`;
}

async function main() {
  const episode = path.join(FIXTURE_DIR, 'episode.json');
  const rows: BenchRow[] = [];
  for (const concurrency of [2, 4, 6]) {
    console.log(`concurrency ${concurrency}...`);
    const out = path.join(STUDIO_ROOT, 'out', 'bench', `long-c${concurrency}.mp4`);
    const r = await runRender({ episode, concurrency, out, contactSheet: false }, () => undefined);
    rows.push({ concurrency, bundleSeconds: r.bundleSeconds, renderSeconds: r.renderSeconds });
    console.log(`  render ${r.renderSeconds.toFixed(1)}s`);
  }
  const cpus = os.cpus();
  const machine = `${cpus[0]?.model ?? 'unknown CPU'} (${cpus.length} luồng), ${(os.totalmem() / 2 ** 30).toFixed(0)} GB RAM, ${os.platform()}`;
  const file = path.join(REPO_ROOT, 'docs', 'superpowers', 'notes', '2026-12-09-render-benchmark.md');
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, benchReport(rows, machine, new Date().toISOString().slice(0, 10)));
  console.log(`wrote ${path.relative(REPO_ROOT, file)}`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((e) => {
    console.error(e);
    process.exit(1);
  });
}
