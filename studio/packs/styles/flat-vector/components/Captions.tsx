import React, { useMemo } from 'react';
import { z } from 'zod';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { captionLineAt, sampleWords } from '../../../../core/captions';
import { useEpisodeContext } from '../../../../core/episode-context';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';

const schema = z.object({
  style: z.enum(['bar', 'karaoke']).default('bar'),
  /** Used only when the episode provides no words (previews). */
  sampleText: z.string().max(200).optional(),
});
type Props = z.infer<typeof schema>;

const Captions: React.FC<Props> = ({ style, sampleText }) => {
  const { safe, u, height } = useLayout();
  const { words: ctxWords, sceneStartFrame } = useEpisodeContext();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const words = useMemo(() => (ctxWords.length ? ctxWords : sampleWords(sampleText ?? '')), [ctxWords, sampleText]);
  const line = captionLineAt(words, (frame + sceneStartFrame) / fps);
  if (!line) return null;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: 'absolute',
          left: safe.x,
          width: safe.w,
          bottom: height - (safe.y + safe.h),
          display: 'flex',
          justifyContent: 'center',
        }}
      >
        <div
          style={{
            background: 'rgba(20,20,24,0.82)',
            borderRadius: 1.2 * u,
            padding: `${u}px ${2 * u}px`,
            fontFamily: tokens.font.family,
            fontWeight: 700,
            fontSize: 4.2 * u,
            color: tokens.colors.white,
            textAlign: 'center',
            maxWidth: safe.w,
          }}
        >
          {line.words.map((w, i) => (
            <span key={i} style={{ color: style === 'karaoke' && i === line.activeIndex ? tokens.colors.highlight : undefined }}>
              {w.word}{i < line.words.length - 1 ? ' ' : ''}
            </span>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: Captions,
  meta: {
    name: 'Captions',
    description: 'Burned-in subtitles timed to the narration words. Episodes add it automatically when captions are on; only use it as a layer for special cases.',
    aspects: ['16:9', '9:16'],
    previewSeconds: 3,
    exampleProps: { style: 'karaoke', sampleText: 'Every school bus in America has the same color for a reason' },
  },
});
