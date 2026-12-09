import type { StyleComponent, StylePack } from '../../../core/pack';
import BackdropSet from './components/BackdropSet';
import CalloutArrow from './components/CalloutArrow';
import ChapterCard from './components/ChapterCard';
import LabeledObjectScene from './components/LabeledObjectScene';
import PeopleSilhouettes from './components/PeopleSilhouettes';
import StatNumber from './components/StatNumber';
import TitleCard from './components/TitleCard';
import VehicleSet from './components/VehicleSet';
import { tokens } from './tokens';

const components: StyleComponent[] = [
  TitleCard,
  ChapterCard,
  StatNumber,
  LabeledObjectScene,
  BackdropSet,
  VehicleSet,
  PeopleSilhouettes,
  CalloutArrow,
];

export const flatVector: StylePack = {
  name: 'flat-vector',
  tokens,
  components: Object.fromEntries(components.map((c) => [c.meta.name, c])),
};

export default flatVector;
