import React from 'react';
import { Composition } from 'remotion';
import { ComponentPreview, previewMetadata, type PreviewProps } from '../core/compositions/ComponentPreview';
import { loadPackFonts } from '../packs/styles/flat-vector/fonts';

loadPackFonts();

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
  </>
);
