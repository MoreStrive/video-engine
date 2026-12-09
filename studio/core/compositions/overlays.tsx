import React from 'react';
import { AbsoluteFill, Audio, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import type { StylePack } from '../pack';
import type { EpisodeSpec } from '../schema/episode';
import { musicVolumeAt, secToFrames, type Word } from '../timing';

export const CHAPTER_SECONDS = 2.5;
const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

export const ChapterOverlay: React.FC<{ pack: StylePack; number: number; title: string }> = ({ pack, number, title }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const card = pack.components.ChapterCard;
  if (!card) return null;
  const dur = Math.round(CHAPTER_SECONDS * fps);
  const props = card.schema.parse({ number, title, variant: 'banner' });
  return (
    <AbsoluteFill style={{ opacity: interpolate(frame, [dur - 10, dur], [1, 0], clamp) }}>
      <card.Component {...props} />
    </AbsoluteFill>
  );
};

export const CaptionsOverlay: React.FC<{ pack: StylePack }> = ({ pack }) => {
  const cap = pack.components.Captions;
  if (!cap) return null;
  const props = cap.schema.parse({ style: 'bar' });
  return (
    <AbsoluteFill>
      <cap.Component {...props} />
    </AbsoluteFill>
  );
};

export const HookOverlay: React.FC<{ pack: StylePack; text: string }> = ({ pack, text }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const title = pack.components.TitleCard;
  if (!title) return null;
  const props = title.schema.parse({ title: text });
  const end = 2 * fps;
  return (
    <AbsoluteFill style={{ backgroundColor: 'rgba(255,255,255,0.82)', opacity: interpolate(frame, [end - 10, end], [1, 0], clamp) }}>
      <title.Component {...props} />
    </AbsoluteFill>
  );
};

export const EpisodeAudio: React.FC<{ spec: EpisodeSpec; words: Word[]; startSeconds: number }> = ({
  spec,
  words,
  startSeconds,
}) => {
  const { fps } = useVideoConfig();
  const startFrom = secToFrames(startSeconds, fps);
  return (
    <>
      <Audio src={staticFile(`episode/${spec.audio.narration}`)} startFrom={startFrom} />
      {spec.audio.music ? (
        <Audio
          src={staticFile(`episode/${spec.audio.music}`)}
          loop
          startFrom={startFrom}
          volume={(f) => musicVolumeAt(f / fps, words)}
        />
      ) : null}
    </>
  );
};
