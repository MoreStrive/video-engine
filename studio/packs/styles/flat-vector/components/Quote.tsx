import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, interpolate, useCurrentFrame } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { SafeArea } from '../ui';

const schema = z.object({ text: z.string().min(1).max(220), source: z.string().min(1).max(60) });
type Props = z.infer<typeof schema>;

const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

const Quote: React.FC<Props> = ({ text, source }) => {
  const { safe, u } = useLayout();
  const frame = useCurrentFrame();
  const words = text.split(/\s+/).filter(Boolean);
  const size = Math.max(3.4 * u, Math.min(6.5 * u, 6.5 * u * Math.sqrt(90 / text.length)));
  const sourceAt = words.length * 2 + 6;
  return (
    <AbsoluteFill>
      <SafeArea>
        <div style={{ position: 'relative', width: safe.w * 0.8 }}>
          <div
            style={{
              position: 'absolute',
              left: -2 * u,
              top: -9 * u,
              fontFamily: tokens.font.family,
              fontWeight: 900,
              fontSize: 18 * u,
              color: tokens.colors.accent,
              opacity: 0.9,
              lineHeight: 1,
            }}
          >
            “
          </div>
          <div style={{ fontFamily: tokens.font.family, fontWeight: 700, fontSize: size, lineHeight: 1.25, color: tokens.colors.ink }}>
            {words.map((w, i) => (
              <span key={i} style={{ opacity: interpolate(frame, [i * 2, i * 2 + 8], [0.15, 1], clamp) }}>
                {w}{' '}
              </span>
            ))}
          </div>
          <div
            style={{
              marginTop: 3 * u,
              fontFamily: tokens.font.family,
              fontSize: 3 * u,
              color: tokens.colors.muted,
              opacity: interpolate(frame, [sourceAt, sourceAt + 10], [0, 1], clamp),
            }}
          >
            — {source}
          </div>
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: Quote,
  meta: {
    name: 'Quote',
    description: 'A short quotation revealed word by word, with its source. Use for direct quotes from laws, officials or documents.',
    aspects: ['16:9', '9:16'],
    exampleProps: { text: 'The safest way to get to school is on a school bus.', source: 'NHTSA' },
  },
});
