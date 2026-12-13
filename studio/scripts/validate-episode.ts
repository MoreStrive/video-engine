import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { getPack } from '../core/packs';
import { EpisodeSpecSchema } from '../core/schema/episode';
import { validateEpisode } from '../core/validate';

/** Every problem with an episode.json, as one line each; empty when it can be rendered. */
export function checkEpisodeFile(file: string): string[] {
  let raw: unknown;
  try {
    raw = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (e) {
    return [`cannot read ${file}: ${(e as Error).message}`];
  }
  const parsed = EpisodeSpecSchema.safeParse(raw);
  if (!parsed.success) {
    return parsed.error.issues.map((i) => `${i.path.join('.') || '(root)'}: ${i.message}`);
  }
  try {
    return validateEpisode(parsed.data, getPack(parsed.data.style));
  } catch (e) {
    return [(e as Error).message];
  }
}

function main(): void {
  const file = process.argv[2];
  if (!file) {
    console.error('usage: validate-episode <episode.json>');
    process.exit(2);
  }
  const errors = checkEpisodeFile(path.resolve(file));
  if (errors.length) {
    for (const e of errors) console.log(`ERROR: ${e}`);
    process.exit(1);
  }
  console.log('OK');
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
