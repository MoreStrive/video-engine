import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import flatVector from '../packs/styles/flat-vector';
import { buildEpisodeSchema, buildRegistry } from '../scripts/lib/registry';
import { STUDIO_ROOT } from '../scripts/lib/paths';

const readJson = (p: string) => JSON.parse(fs.readFileSync(path.join(STUDIO_ROOT, p), 'utf8'));

describe('flat-vector pack', () => {
  it('keys components by their meta name', () => {
    for (const [key, c] of Object.entries(flatVector.components)) expect(c.meta.name).toBe(key);
  });

  it('has example props that satisfy each schema', () => {
    for (const c of Object.values(flatVector.components)) {
      const r = c.schema.safeParse(c.meta.exampleProps);
      expect(r.success, `${c.meta.name}: ${r.success ? '' : r.error.message}`).toBe(true);
    }
  });
});

describe('buildRegistry', () => {
  it('emits only the keys the backend accepts, sorted by name', () => {
    const reg = buildRegistry(flatVector);
    expect(Object.keys(reg)).toEqual(['components']);
    const names = reg.components.map((c) => c.name);
    expect(names).toEqual([...names].sort());
    for (const c of reg.components) {
      expect(Object.keys(c).sort()).toEqual(['aspects', 'description', 'exampleProps', 'name', 'propsSchema']);
      expect(c.propsSchema.type).toBe('object');
      expect(c.propsSchema).not.toHaveProperty('$schema');
    }
  });

  it('matches the committed registry.json and episode.schema.json', () => {
    expect(readJson('packs/styles/flat-vector/registry.json')).toEqual(buildRegistry(flatVector));
    expect(readJson('schema/episode.schema.json')).toEqual(buildEpisodeSchema());
  });
});
