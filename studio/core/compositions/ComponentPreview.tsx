import React, { useMemo } from 'react';
import { AbsoluteFill, type CalculateMetadataFunction } from 'remotion';
import { ASPECT_SIZE, type Aspect } from '../layout';
import { getPack } from '../packs';

export type PreviewProps = { style: string; component: string; props: Record<string, unknown>; aspect: Aspect };

export const ComponentPreview: React.FC<PreviewProps> = ({ style, component, props }) => {
  const pack = getPack(style);
  const c = pack.components[component];
  if (!c) throw new Error(`Unknown component: ${component}`);
  const parsed = useMemo(() => c.schema.parse(props), [c, props]);
  return (
    <AbsoluteFill style={{ backgroundColor: pack.tokens.colors.background }}>
      <c.Component {...parsed} />
    </AbsoluteFill>
  );
};

export const previewMetadata: CalculateMetadataFunction<PreviewProps> = ({ props }) => {
  const c = getPack(props.style).components[props.component];
  return { ...ASPECT_SIZE[props.aspect], fps: 30, durationInFrames: Math.round((c?.meta.previewSeconds ?? 5) * 30) };
};
