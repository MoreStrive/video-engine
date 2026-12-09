import type { StyleComponent, StylePack } from '../../../core/pack';
import ChapterCard from './components/ChapterCard';
import StatNumber from './components/StatNumber';
import TitleCard from './components/TitleCard';
import { tokens } from './tokens';

const components: StyleComponent[] = [TitleCard, ChapterCard, StatNumber];

export const flatVector: StylePack = {
  name: 'flat-vector',
  tokens,
  components: Object.fromEntries(components.map((c) => [c.meta.name, c])),
};

export default flatVector;
