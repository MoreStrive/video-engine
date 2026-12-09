import type { StyleComponent, StylePack } from '../../../core/pack';
import BackdropSet from './components/BackdropSet';
import CalloutArrow from './components/CalloutArrow';
import Captions from './components/Captions';
import ChapterCard from './components/ChapterCard';
import Comparison from './components/Comparison';
import LabeledObjectScene from './components/LabeledObjectScene';
import PeopleSilhouettes from './components/PeopleSilhouettes';
import Quote from './components/Quote';
import RankList from './components/RankList';
import StatNumber from './components/StatNumber';
import Timeline from './components/Timeline';
import TitleCard from './components/TitleCard';
import USMap from './components/USMap';
import VehicleSet from './components/VehicleSet';
import { thumbnail } from './thumbnail';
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
  USMap,
  Timeline,
  Comparison,
  Quote,
  RankList,
  Captions,
];

export const flatVector: StylePack = {
  name: 'flat-vector',
  tokens,
  components: Object.fromEntries(components.map((c) => [c.meta.name, c])),
  thumbnail,
};

export default flatVector;
