import React from 'react';
import { Composition, Still } from 'remotion';
import { ComponentPreview, previewMetadata, type PreviewProps } from '../core/compositions/ComponentPreview';
import { ContactSheet, contactSheetMetadata } from '../core/compositions/ContactSheet';
import { Episode, episodeMetadata } from '../core/compositions/Episode';
import { Thumbnail } from '../core/compositions/Thumbnail';
import { Short, shortMetadata } from '../core/compositions/Short';
import { EpisodeSpecSchema, WordsSchema } from '../core/schema/episode';
import fixtureSpec from '../fixtures/sample-1min/episode.json';
import fixtureThumb from '../fixtures/sample-1min/thumbnail.json';
import fixtureWords from '../fixtures/sample-1min/voice/words.json';
import { loadPackFonts } from '../packs/styles/flat-vector/fonts';

loadPackFonts();

const spec = EpisodeSpecSchema.parse(fixtureSpec);
const words = WordsSchema.parse(fixtureWords);

const previewDefaults: PreviewProps = {
  style: 'flat-vector',
  component: 'TitleCard',
  props: { title: 'Every Rule Explained' },
  aspect: '16:9',
};

export const Root: React.FC = () => (
  <>
    <Composition
      id="ComponentPreview"
      component={ComponentPreview}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={150}
      defaultProps={previewDefaults}
      calculateMetadata={previewMetadata}
    />
    <Composition
      id="Episode"
      component={Episode}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={1800}
      defaultProps={{ spec, words }}
      calculateMetadata={episodeMetadata}
    />
    <Composition
      id="Short"
      component={Short}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={900}
      defaultProps={{ spec, words, range: [6, 37] as [number, number], hook: 'Why are school buses yellow?' }}
      calculateMetadata={shortMetadata}
    />
    <Still
      id="Thumbnail"
      component={Thumbnail}
      width={1280}
      height={720}
      defaultProps={{ style: 'flat-vector', props: fixtureThumb as Record<string, unknown> }}
    />
    <Composition
      id="ContactSheet"
      component={ContactSheet}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={1800}
      defaultProps={{ spec, words }}
      calculateMetadata={contactSheetMetadata}
    />
  </>
);
