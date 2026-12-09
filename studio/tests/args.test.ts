import { describe, expect, it } from 'vitest';
import { parseRenderArgs } from '../scripts/lib/args';

describe('parseRenderArgs', () => {
  it('parses a long render', () => {
    expect(parseRenderArgs(['ep/episode.json'])).toEqual({ episode: 'ep/episode.json', contactSheet: false });
  });

  it('parses a short with hook, output and concurrency', () => {
    expect(parseRenderArgs(['e.json', '--short', '6-37.5', '--hook', 'Why yellow?', '--out', 'x.mp4', '--concurrency', '4'])).toEqual({
      episode: 'e.json',
      short: [6, 37.5],
      hook: 'Why yellow?',
      out: 'x.mp4',
      concurrency: 4,
      contactSheet: false,
    });
  });

  it('parses thumbnail and contact sheet modes', () => {
    expect(parseRenderArgs(['e.json', '--thumbnail', 't.json']).thumbnail).toBe('t.json');
    expect(parseRenderArgs(['e.json', '--contact-sheet']).contactSheet).toBe(true);
  });

  it('rejects bad input', () => {
    expect(() => parseRenderArgs([])).toThrow(/usage/);
    expect(() => parseRenderArgs(['e.json', '--short', 'abc'])).toThrow(/--short/);
    expect(() => parseRenderArgs(['e.json', '--short', '10-5'])).toThrow(/--short/);
    expect(() => parseRenderArgs(['e.json', '--concurrency', '0'])).toThrow(/--concurrency/);
    expect(() => parseRenderArgs(['e.json', '--short', '1-5', '--thumbnail', 't.json'])).toThrow(/only one/);
    expect(() => parseRenderArgs(['e.json', '--bogus'])).toThrow(/unknown option/);
  });
});
