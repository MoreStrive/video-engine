import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import type { StyleThumbnail } from '../../../core/pack';
import { tokens } from './tokens';
import { FitText, FluentObject, hexColor, objectSchema } from './ui';

const schema = z.object({
  headline: z.string().min(1).max(40),
  object: objectSchema,
  accent: hexColor.default('#F4B400'),
});
type Props = z.infer<typeof schema>;

/** Splits the headline into two lines of similar length. */
const twoLines = (text: string): string[] => {
  const words = text.split(/\s+/);
  if (words.length < 2) return [text];
  let best = 1;
  let bestDiff = Infinity;
  for (let i = 1; i < words.length; i++) {
    const diff = Math.abs(words.slice(0, i).join(' ').length - words.slice(i).join(' ').length);
    if (diff < bestDiff) {
      best = i;
      bestDiff = diff;
    }
  }
  return [words.slice(0, best).join(' '), words.slice(best).join(' ')];
};

const ThumbnailComponent: React.FC<Props> = ({ headline, object, accent }) => {
  const W = 1280;
  const H = 720;
  return (
    <AbsoluteFill style={{ backgroundColor: accent }}>
      <div style={{ position: 'absolute', left: 0, bottom: 0, width: W, height: 26, background: tokens.colors.ink }} />
      <div
        style={{
          position: 'absolute',
          left: 56,
          top: 0,
          height: H,
          width: W * 0.5,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'flex-start',
          gap: 8,
        }}
      >
        {twoLines(headline.toUpperCase()).map((line, i) => (
          <FitText
            key={i}
            text={line}
            maxWidth={W * 0.5}
            maxSize={170}
            weight={900}
            color={tokens.colors.ink}
            style={{ textAlign: 'left', WebkitTextStroke: `8px ${tokens.colors.white}`, paintOrder: 'stroke fill' }}
          />
        ))}
      </div>
      <div
        style={{
          position: 'absolute',
          right: 60,
          top: H * 0.14,
          width: H * 0.72,
          height: H * 0.72,
          borderRadius: '50%',
          background: tokens.colors.white,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          transform: 'rotate(-6deg)',
          boxShadow: `14px 14px 0 ${tokens.colors.ink}`,
        }}
      >
        <FluentObject slug={object} size={H * 0.52} />
      </div>
    </AbsoluteFill>
  );
};

export const thumbnail: StyleThumbnail = { schema, Component: ThumbnailComponent };
