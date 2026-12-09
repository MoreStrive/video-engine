import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { renderStill, selectComposition } from '@remotion/renderer';
import { getPack } from '../core/packs';
import type { Aspect } from '../core/layout';
import { bundleStudio } from './lib/bundle';
import { STUDIO_ROOT } from './lib/paths';
import { LIMITS, analyzePng, diffRatio } from './lib/pixels';
import { preparePublicDir } from './lib/public-dir';

const FRACTIONS = [0.1, 0.5, 0.9];
const aspectTag = (a: Aspect) => a.replace(':', 'x');

export async function checkComponents(names: string[], opts: { update: boolean; style?: string }): Promise<string[]> {
  const style = opts.style ?? 'flat-vector';
  const pack = getPack(style);
  const errors: string[] = [];

  const tsc = spawnSync('npx', ['tsc', '--noEmit', '-p', '.'], { cwd: STUDIO_ROOT, stdio: 'inherit', shell: true });
  if (tsc.status !== 0) return ['tsc failed'];

  for (const name of names) {
    const c = pack.components[name];
    if (!c) {
      errors.push(`${name}: unknown component`);
      continue;
    }
    const r = c.schema.safeParse(c.meta.exampleProps);
    if (!r.success) errors.push(`${name}: exampleProps invalid: ${r.error.message}`);
  }
  if (errors.length) return errors;

  const publicDir = preparePublicDir({ style });
  let serveUrl: string | undefined;
  try {
    serveUrl = await bundleStudio(publicDir);
    for (const name of names) {
      const c = pack.components[name];
      for (const aspect of c.meta.aspects) {
        const inputProps = { style, component: name, props: c.meta.exampleProps, aspect };
        const composition = await selectComposition({ serveUrl, id: 'ComponentPreview', inputProps });
        for (const frac of FRACTIONS) {
          const frame = Math.min(composition.durationInFrames - 1, Math.round(frac * composition.durationInFrames));
          const file = `${aspectTag(aspect)}-${Math.round(frac * 100)}.png`;
          const output = path.join(STUDIO_ROOT, 'out', 'check', name, file);
          fs.mkdirSync(path.dirname(output), { recursive: true });
          const t0 = Date.now();
          await renderStill({ composition, serveUrl, output, inputProps, frame, imageFormat: 'png', scale: 0.5 });
          const ms = Date.now() - t0;
          const buf = fs.readFileSync(output);
          const where = `${name} ${aspect} @${Math.round(frac * 100)}%`;
          console.log(`rendered ${where} in ${ms}ms`);
          const stats = analyzePng(buf, pack.tokens.colors.background);
          if (stats.lumaStd < LIMITS.blankStd) errors.push(`${where}: frame looks blank (std ${stats.lumaStd.toFixed(2)})`);
          if (!c.meta.fullBleed && stats.edgeRatio > LIMITS.edgeRatio) {
            errors.push(`${where}: content touches the frame edge (${(stats.edgeRatio * 100).toFixed(2)}%)`);
          }
          const snap = path.join(STUDIO_ROOT, 'snapshots', name, file);
          if (opts.update || !fs.existsSync(snap)) {
            fs.mkdirSync(path.dirname(snap), { recursive: true });
            fs.copyFileSync(output, snap);
            console.log(`snapshot written: ${path.relative(STUDIO_ROOT, snap)}`);
          } else {
            const d = diffRatio(buf, fs.readFileSync(snap));
            if (d > LIMITS.diff) errors.push(`${where}: differs from snapshot by ${(d * 100).toFixed(2)}%`);
          }
        }
      }
      console.log(`checked ${name}`);
    }
  } finally {
    fs.rmSync(publicDir, { recursive: true, force: true });
    if (serveUrl) fs.rmSync(serveUrl, { recursive: true, force: true });
  }
  return errors;
}

async function main() {
  const args = process.argv.slice(2);
  const update = args.includes('--update');
  const all = args.includes('--all');
  const names = all ? Object.keys(getPack('flat-vector').components).sort() : args.filter((a) => !a.startsWith('--'));
  if (names.length === 0) {
    console.error('usage: check-component <Name...> | --all [--update]');
    process.exit(2);
  }
  const errors = await checkComponents(names, { update });
  if (errors.length) {
    errors.forEach((e) => console.error(`FAIL ${e}`));
    process.exit(1);
  }
  console.log(`OK: ${names.length} component(s)`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
