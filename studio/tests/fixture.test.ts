import { describe, expect, it } from 'vitest';
import flatVector from '../packs/styles/flat-vector';
import { EpisodeSpecSchema, WordsSchema } from '../core/schema/episode';
import { validateEpisode } from '../core/validate';
import spec from '../fixtures/sample-1min/episode.json';
import words from '../fixtures/sample-1min/voice/words.json';
import { makeFixtureWords } from '../scripts/make-fixture';

describe('sample-1min fixture', () => {
  it('is a valid 60s episode for flat-vector', () => {
    const parsed = EpisodeSpecSchema.parse(spec);
    expect(parsed.duration).toBe(60);
    expect(validateEpisode(parsed, flatVector)).toEqual([]);
  });

  it('uses every component except ChapterCard and Captions (added by the composition)', () => {
    const used = new Set(EpisodeSpecSchema.parse(spec).scenes.flatMap((s) => s.layers.map((l) => l.component)));
    for (const name of Object.keys(flatVector.components)) {
      if (name === 'ChapterCard' || name === 'Captions') continue;
      expect(used.has(name), name).toBe(true);
    }
  });

  it('has committed words matching the generator', () => {
    expect(WordsSchema.parse(words)).toEqual(makeFixtureWords());
    expect(words[words.length - 1].end).toBeLessThanOrEqual(60);
  });
});
