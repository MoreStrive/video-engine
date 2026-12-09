import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, SafeArea, useEnter } from '../ui';

const schema = z.object({
  title: z.string().min(1).max(80),
  subtitle: z.string().max(120).optional(),
});
type Props = z.infer<typeof schema>;

const TitleCard: React.FC<Props> = ({ title, subtitle }) => {
  const { safe, u } = useLayout();
  const t = useEnter();
  const s = useEnter(8);
  return (
    <AbsoluteFill>
      <SafeArea style={{ gap: 2 * u }}>
        <div style={{ opacity: t, transform: `translateY(${(1 - t) * 4 * u}px)` }}>
          <FitText text={title} maxWidth={safe.w * 0.9} maxSize={14 * u} weight={900} />
        </div>
        {subtitle ? (
          <div
            style={{
              opacity: s,
              fontFamily: tokens.font.family,
              fontWeight: 400,
              fontSize: 4 * u,
              color: tokens.colors.muted,
              textAlign: 'center',
              maxWidth: safe.w * 0.8,
            }}
          >
            {subtitle}
          </div>
        ) : null}
        <div style={{ width: 20 * u * t, height: 0.8 * u, background: tokens.colors.accent, borderRadius: u }} />
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: TitleCard,
  meta: {
    name: 'TitleCard',
    description: 'Big centered title with an optional subtitle. Use for the opening line and for big statements.',
    aspects: ['16:9', '9:16'],
    exampleProps: { title: 'Every Rule Explained', subtitle: 'Why the rules exist in the first place' },
  },
});
