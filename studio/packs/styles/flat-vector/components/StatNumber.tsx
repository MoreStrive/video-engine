import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, SafeArea, useEnter } from '../ui';

const schema = z.object({
  value: z.number().finite(),
  prefix: z.string().max(4).default(''),
  suffix: z.string().max(12).default(''),
  decimals: z.number().int().min(0).max(2).default(0),
  caption: z.string().min(1).max(90),
});
type Props = z.infer<typeof schema>;

const format = (n: number, decimals: number) =>
  n.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });

const StatNumber: React.FC<Props> = ({ value, prefix, suffix, decimals, caption }) => {
  const { safe, u } = useLayout();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = interpolate(frame, [0, 1.2 * fps], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const c = useEnter(10);
  const finalText = `${prefix}${format(value, decimals)}${suffix}`;
  return (
    <AbsoluteFill>
      <SafeArea style={{ gap: 2 * u }}>
        <FitText
          text={`${prefix}${format(value * p, decimals)}${suffix}`}
          measure={finalText}
          maxWidth={safe.w * 0.9}
          maxSize={20 * u}
          weight={900}
          color={tokens.colors.accent}
        />
        <div
          style={{
            opacity: c,
            fontFamily: tokens.font.family,
            fontWeight: 700,
            fontSize: 4 * u,
            color: tokens.colors.ink,
            textAlign: 'center',
            maxWidth: safe.w * 0.8,
          }}
        >
          {caption}
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: StatNumber,
  meta: {
    name: 'StatNumber',
    description: 'One big number that counts up, with a short caption. Use for a single striking statistic.',
    aspects: ['16:9', '9:16'],
    exampleProps: { value: 480000, suffix: ' buses', caption: 'School buses on US roads every school day' },
  },
});
