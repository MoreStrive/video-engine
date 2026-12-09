import flatVector from '../packs/styles/flat-vector';
import type { StylePack } from './pack';

export const PACKS: Record<string, StylePack> = { [flatVector.name]: flatVector };

export function getPack(name: string): StylePack {
  const pack = PACKS[name];
  if (!pack) throw new Error(`Unknown style pack: ${name}`);
  return pack;
}
