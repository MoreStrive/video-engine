import React, { useMemo } from 'react';
import { AbsoluteFill } from 'remotion';
import { TransitionSeries, linearTiming } from '@remotion/transitions';
import { fade } from '@remotion/transitions/fade';
import { slide } from '@remotion/transitions/slide';
import { EpisodeContextProvider } from './episode-context';
import { FallbackFrame } from './fallback-frame';
import type { Aspect } from './layout';
import type { StylePack } from './pack';
import type { Layer, Scene } from './schema/episode';
import { planSequences } from './sequences';
import type { Word } from './timing';

const LayerView: React.FC<{ layer: Layer; pack: StylePack; aspect: Aspect }> = ({ layer, pack, aspect }) => {
  const c = pack.components[layer.component];
  if (!c) throw new Error(`Unknown component: ${layer.component}`);
  const props = useMemo(() => c.schema.parse(layer.props), [c, layer.props]);
  const el = (
    <AbsoluteFill>
      <c.Component {...props} />
    </AbsoluteFill>
  );
  return c.meta.aspects.includes(aspect) ? el : <FallbackFrame>{el}</FallbackFrame>;
};

export const SceneLayers: React.FC<{ scene: Scene; pack: StylePack; aspect: Aspect }> = ({ scene, pack, aspect }) => (
  <AbsoluteFill style={{ backgroundColor: pack.tokens.colors.background }}>
    {scene.layers.map((layer, i) => (
      <LayerView key={i} layer={layer} pack={pack} aspect={aspect} />
    ))}
  </AbsoluteFill>
);

export const SceneTrack: React.FC<{ scenes: Scene[]; fps: number; pack: StylePack; aspect: Aspect; words: Word[] }> = ({
  scenes,
  fps,
  pack,
  aspect,
  words,
}) => {
  const plans = useMemo(() => planSequences(scenes, fps, pack.tokens.motion.transitionFrames), [scenes, fps, pack]);
  return (
    <TransitionSeries>
      {plans.flatMap((p, i) => {
        const items: React.ReactNode[] = [];
        if (p.transitionIn) {
          items.push(
            <TransitionSeries.Transition
              key={`t-${i}`}
              presentation={p.transitionIn.kind === 'fade' ? fade() : slide({ direction: 'from-right' })}
              timing={linearTiming({ durationInFrames: p.transitionIn.frames })}
            />,
          );
        }
        items.push(
          <TransitionSeries.Sequence key={`s-${p.scene.id}`} durationInFrames={p.durationInFrames}>
            <EpisodeContextProvider value={{ words, sceneStartFrame: p.from }}>
              <SceneLayers scene={p.scene} pack={pack} aspect={aspect} />
            </EpisodeContextProvider>
          </TransitionSeries.Sequence>,
        );
        return items;
      })}
    </TransitionSeries>
  );
};
