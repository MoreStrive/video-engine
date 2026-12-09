import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { STUDIO_ROOT } from '../scripts/lib/paths';
import list from '../scripts/fluent-list.json';
import manifest from '../packs/styles/flat-vector/assets/fluent/manifest.json';
import map from '../packs/styles/flat-vector/assets/maps/us-states.json';
import { toSlug } from '../scripts/fetch-assets';

const assets = path.join(STUDIO_ROOT, 'packs/styles/flat-vector/assets');

describe('fluent assets', () => {
  it('has at least 120 objects with SVG files', () => {
    expect(manifest.objects.length).toBeGreaterThanOrEqual(120);
    for (const o of manifest.objects) {
      const svg = fs.readFileSync(path.join(assets, 'fluent', o.file), 'utf8');
      expect(svg).toMatch(/<svg/);
    }
  });

  it('contains every required object', () => {
    const slugs = new Set(manifest.objects.map((o) => o.slug));
    for (const name of list.required) expect(slugs.has(toSlug(name))).toBe(true);
  });
});

describe('fonts', () => {
  it('ships Inter 400/700/900', () => {
    for (const w of [400, 700, 900]) expect(fs.existsSync(path.join(assets, 'fonts', `inter-${w}.woff2`))).toBe(true);
  });
});

describe('us map', () => {
  it('has 50 states plus DC with paths and centroids', () => {
    expect(map.width).toBe(975);
    expect(map.height).toBe(610);
    expect(map.states).toHaveLength(51);
    for (const s of map.states) {
      expect(s.code).toMatch(/^[A-Z]{2}$/);
      expect(s.d.startsWith('M')).toBe(true);
      expect(Number.isFinite(s.cx) && Number.isFinite(s.cy)).toBe(true);
    }
  });
});

describe('licenses', () => {
  it('documents every third-party asset', () => {
    const text = fs.readFileSync(path.join(assets, 'LICENSES.md'), 'utf8');
    expect(text).toMatch(/Fluent Emoji/);
    expect(text).toMatch(/MIT/);
    expect(text).toMatch(/Inter/);
    expect(text).toMatch(/SIL Open Font License/);
    expect(text).toMatch(/us-atlas/);
  });
});

describe('toSlug', () => {
  it('lowercases and dashes names', () => {
    expect(toSlug('Police car')).toBe('police-car');
    expect(toSlug('High-speed train')).toBe('high-speed-train');
    expect(toSlug('1st place medal')).toBe('1st-place-medal');
  });
});
