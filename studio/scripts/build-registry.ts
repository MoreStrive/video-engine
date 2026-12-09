import fs from 'node:fs';
import path from 'node:path';
import { PACKS } from '../core/packs';
import { buildEpisodeSchema, buildRegistry } from './lib/registry';
import { STUDIO_ROOT, packDir } from './lib/paths';

const check = process.argv.includes('--check');
const files: [string, unknown][] = [
  ...Object.values(PACKS).map((p) => [path.join(packDir(p.name), 'registry.json'), buildRegistry(p)] as [string, unknown]),
  [path.join(STUDIO_ROOT, 'schema', 'episode.schema.json'), buildEpisodeSchema()],
];

let stale = 0;
for (const [file, data] of files) {
  const text = JSON.stringify(data, null, 2) + '\n';
  if (check) {
    const current = fs.existsSync(file) ? fs.readFileSync(file, 'utf8') : '';
    if (current !== text) {
      console.error(`out of date: ${path.relative(STUDIO_ROOT, file)} (run npm run build-registry)`);
      stale++;
    }
  } else {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, text);
    console.log(`wrote ${path.relative(STUDIO_ROOT, file)}`);
  }
}
if (stale) process.exit(1);
