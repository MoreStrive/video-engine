import { describe, expect, it } from 'vitest';
import flatVector from '../packs/styles/flat-vector';
import thumb from '../fixtures/sample-1min/thumbnail.json';
import { CONTACT, contactSheetHeight } from '../core/compositions/ContactSheet';

describe('flat-vector thumbnail', () => {
  it('accepts the fixture thumbnail props and fills the default accent', () => {
    const parsed = flatVector.thumbnail.schema.parse({ headline: 'Every Bus Rule', object: 'bus' });
    expect(parsed.accent).toMatch(/^#/);
    expect(flatVector.thumbnail.schema.safeParse(thumb).success).toBe(true);
  });

  it('rejects unknown objects and long headlines', () => {
    expect(flatVector.thumbnail.schema.safeParse({ headline: 'x', object: 'not-a-thing' }).success).toBe(false);
    expect(flatVector.thumbnail.schema.safeParse({ headline: 'x'.repeat(41), object: 'bus' }).success).toBe(false);
  });
});

describe('contactSheetHeight', () => {
  it('uses one row per four scenes', () => {
    expect(contactSheetHeight(1)).toBe(CONTACT.cellH + CONTACT.labelH);
    expect(contactSheetHeight(10)).toBe(3 * (CONTACT.cellH + CONTACT.labelH));
  });
});
