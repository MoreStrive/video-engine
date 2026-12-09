import React from 'react';
import { AbsoluteFill, Sequence, useVideoConfig, type CalculateMetadataFunction } from 'remotion';
import { EpisodeContextProvider } from '../episode-context';
import { getPack } from '../packs';
import { SceneTrack } from '../scene-track';
import type { EpisodeSpec } from '../schema/episode';
import { secToFrames, type Word } from '../timing';
import { CHAPTER_SECONDS, CaptionsOverlay, ChapterOverlay, EpisodeAudio } from './overlays';

export type EpisodeProps = { spec: EpisodeSpec; words: Word[] };

export const Episode: React.FC<EpisodeProps> = ({ spec, words }) => {
  const pack = getPack(spec.style);
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ backgroundColor: pack.tokens.colors.background }}>
      <SceneTrack scenes={spec.scenes} fps={fps} pack={pack} aspect="16:9" words={words} />
      {spec.chapters.map((c, i) => (
        <Sequence key={i} from={secToFrames(c.start, fps)} durationInFrames={Math.round(CHAPTER_SECONDS * fps)}>
          <ChapterOverlay pack={pack} number={i + 1} title={c.title} />
        </Sequence>
      ))}
      {spec.captions ? (
        <EpisodeContextProvider value={{ words, sceneStartFrame: 0 }}>
          <CaptionsOverlay pack={pack} />
        </EpisodeContextProvider>
      ) : null}
      <EpisodeAudio spec={spec} words={words} startSeconds={0} />
    </AbsoluteFill>
  );
};

export const episodeMetadata: CalculateMetadataFunction<EpisodeProps> = ({ props }) => ({
  durationInFrames: secToFrames(props.spec.duration, props.spec.fps),
  fps: props.spec.fps,
  width: 1920,
  height: 1080,
});
