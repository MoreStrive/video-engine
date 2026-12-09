import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, SafeArea, useEnter } from '../ui';

const schema = z.object({
  number: z.number().int().min(1).max(99),
  title: z.string().min(1).max(60),
  variant: z.enum(['full', 'banner']).default('full'),
});
type Props = z.infer<typeof schema>;

const ChapterCard: React.FC<Props> = ({ number, title, variant }) => {
  const { safe, u } = useLayout();
  const t = useEnter();
  if (variant === 'banner') {
    return (
      <AbsoluteFill>
        <div
          style={{
            position: 'absolute',
            left: safe.x,
            top: safe.y,
            transform: `translateX(${(t - 1) * 40 * u}px)`,
            background: tokens.colors.ink,
            color: tokens.colors.white,
            fontFamily: tokens.font.family,
            borderRadius: u,
            padding: `${1.2 * u}px ${2.4 * u}px`,
            display: 'flex',
            gap: 1.6 * u,
            alignItems: 'baseline',
            maxWidth: safe.w * 0.8,
          }}
        >
          <span style={{ fontWeight: 900, fontSize: 3 * u, color: tokens.colors.highlight }}>{number}</span>
          <span style={{ fontWeight: 700, fontSize: 3 * u, whiteSpace: 'nowrap' }}>{title}</span>
        </div>
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill>
      <SafeArea style={{ gap: 2 * u }}>
        <div
          style={{
            opacity: t,
            fontFamily: tokens.font.family,
            fontWeight: 900,
            fontSize: 3.5 * u,
            letterSpacing: 0.6 * u,
            color: tokens.colors.accent,
          }}
        >
          CHAPTER {number}
        </div>
        <div style={{ opacity: t, transform: `scale(${0.9 + 0.1 * t})` }}>
          <FitText text={title} maxWidth={safe.w * 0.9} maxSize={11 * u} weight={900} />
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: ChapterCard,
  meta: {
    name: 'ChapterCard',
    description: 'Chapter title. "full" fills the screen between chapters; "banner" is a small tag in the top-left corner.',
    aspects: ['16:9', '9:16'],
    exampleProps: { number: 2, title: 'The Rules', variant: 'full' },
  },
});
