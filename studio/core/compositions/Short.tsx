import React, { useMemo } from 'react';
import { AbsoluteFill, Sequence, useVideoConfig, type CalculateMetadataFunction } from 'remotion';
import { EpisodeContextProvider } from '../episode-context';
import { getPack } from '../packs';
import { SceneTrack } from '../scene-track';
import type { EpisodeSpec } from '../schema/episode';
import { sliceScenes, sliceWords } from '../sequences';
import { secToFrames, type Word } from '../timing';
import { CaptionsOverlay, EpisodeAudio, HookOverlay } from './overlays';

export type ShortProps = { spec: EpisodeSpec; words: Word[]; range: [number, number]; hook?: string };

export const Short: React.FC<ShortProps> = ({ spec, words, range, hook }) => {
  const pack = getPack(spec.style);
  const { fps } = useVideoConfig();
  const [start, end] = range;
  const scenes = useMemo(() => sliceScenes(spec.scenes, start, end), [spec, start, end]);
  const local = useMemo(() => sliceWords(words, start, end), [words, start, end]);
  return (
    <AbsoluteFill style={{ backgroundColor: pack.tokens.colors.background }}>
      <SceneTrack scenes={scenes} fps={fps} pack={pack} aspect="9:16" words={local} />
      {spec.captions ? (
        <EpisodeContextProvider value={{ words: local, sceneStartFrame: 0 }}>
          <CaptionsOverlay pack={pack} />
        </EpisodeContextProvider>
      ) : null}
      {hook ? (
        <Sequence durationInFrames={2 * fps}>
          <HookOverlay pack={pack} text={hook} />
        </Sequence>
      ) : null}
      <EpisodeAudio spec={spec} words={local} startSeconds={start} />
    </AbsoluteFill>
  );
};

export const shortMetadata: CalculateMetadataFunction<ShortProps> = ({ props }) => ({
  durationInFrames: secToFrames(props.range[1] - props.range[0], props.spec.fps),
  fps: props.spec.fps,
  width: 1080,
  height: 1920,
});
