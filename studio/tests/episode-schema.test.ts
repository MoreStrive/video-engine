import { describe, expect, it } from 'vitest';
import { EpisodeSpecSchema } from '../core/schema/episode';

function makeSpec(overrides: Record<string, unknown> = {}) {
  return {
    version: 1,
    style: 'flat-vector',
    fps: 30,
    audio: { narration: 'voice/narration.wav', words: 'voice/words.json' },
    chapters: [{ title: 'Intro', start: 0 }],
    duration: 10,
    scenes: [
      { id: 's1', start: 0, end: 4, layers: [{ component: 'TitleCard', props: { title: 'Hi' } }] },
      { id: 's2', start: 4, end: 10, transition: 'fade', layers: [{ component: 'TitleCard', props: { title: 'Yo' } }] },
    ],
    ...overrides,
  };
}

const messages = (input: unknown) => {
  const r = EpisodeSpecSchema.safeParse(input);
  return r.success ? [] : r.error.issues.map((i) => i.message);
};

describe('EpisodeSpecSchema', () => {
  it('accepts a valid spec and fills defaults', () => {
    const spec = EpisodeSpecSchema.parse(makeSpec());
    expect(spec.captions).toBe(true);
    expect(spec.scenes[0].transition).toBe('cut');
  });

  it('rejects a gap between scenes', () => {
    const spec = makeSpec();
    (spec.scenes as Array<{ start: number }>)[1].start = 4.5;
    expect(messages(spec).join()).toMatch(/must start where scene 0 ends/);
  });

  it('rejects a first scene that does not start at 0', () => {
    const spec = makeSpec();
    (spec.scenes as Array<{ start: number }>)[0].start = 1;
    expect(messages(spec).join()).toMatch(/first scene must start at 0/);
  });

  it('rejects a last scene that does not end at duration', () => {
    expect(messages(makeSpec({ duration: 12 })).join()).toMatch(/last scene must end at duration/);
  });

  it('rejects scenes with no layers', () => {
    const spec = makeSpec();
    (spec.scenes as Array<{ layers: unknown[] }>)[0].layers = [];
    expect(messages(spec).length).toBeGreaterThan(0);
  });

  it('rejects duplicate scene ids', () => {
    const spec = makeSpec();
    (spec.scenes as Array<{ id: string }>)[1].id = 's1';
    expect(messages(spec).join()).toMatch(/duplicate scene id/);
  });

  it('rejects chapters out of order or not starting at 0', () => {
    expect(messages(makeSpec({ chapters: [{ title: 'A', start: 1 }] })).join()).toMatch(/first chapter must start at 0/);
    expect(
      messages(makeSpec({ chapters: [{ title: 'A', start: 0 }, { title: 'B', start: 0 }] })).join(),
    ).toMatch(/increasing order/);
  });

  it('rejects an unknown version or fps', () => {
    expect(messages(makeSpec({ version: 2 })).length).toBeGreaterThan(0);
    expect(messages(makeSpec({ fps: 60 })).length).toBeGreaterThan(0);
  });
});
