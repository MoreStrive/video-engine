import { describe, expect, it } from 'vitest';
import { z } from 'zod';
import type { StylePack } from '../core/pack';
import { EpisodeSpecSchema } from '../core/schema/episode';
import { validateEpisode } from '../core/validate';

const pack: StylePack = {
  name: 'fake',
  tokens: { colors: { background: '#ffffff' }, motion: { transitionFrames: 12 } },
  components: {
    Box: {
      meta: { name: 'Box', description: 'A box', aspects: ['16:9'], exampleProps: { size: 1 } },
      schema: z.object({ size: z.number().min(1) }),
      Component: () => null,
    },
  },
  thumbnail: { schema: z.object({}), Component: () => null },
};

const spec = (layers: unknown[], style = 'fake') =>
  EpisodeSpecSchema.parse({
    version: 1,
    style,
    fps: 30,
    audio: { narration: 'n.wav', words: 'w.json' },
    duration: 2,
    scenes: [{ id: 's1', start: 0, end: 2, layers }],
  });

describe('validateEpisode', () => {
  it('accepts known components with valid props', () => {
    expect(validateEpisode(spec([{ component: 'Box', props: { size: 2 } }]), pack)).toEqual([]);
  });

  it('reports unknown components', () => {
    expect(validateEpisode(spec([{ component: 'Nope', props: {} }]), pack)).toEqual([
      'scene s1 layer 0: unknown component "Nope"',
    ]);
  });

  it('reports invalid props with their path', () => {
    const errors = validateEpisode(spec([{ component: 'Box', props: { size: 0 } }]), pack);
    expect(errors).toHaveLength(1);
    expect(errors[0]).toMatch(/^scene s1 layer 0 \(Box\): size: /);
  });

  it('reports a style mismatch', () => {
    expect(validateEpisode(spec([{ component: 'Box', props: { size: 2 } }], 'other'), pack)).toEqual([
      'episode style "other" does not match pack "fake"',
    ]);
  });
});
