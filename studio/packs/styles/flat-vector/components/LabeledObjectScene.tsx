import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { FitText, FluentObject, SafeArea, objectSchema, useEnter } from '../ui';

const schema = z.object({
  items: z.array(z.object({ object: objectSchema, label: z.string().min(1).max(30) })).min(1).max(4),
});
type Props = z.infer<typeof schema>;

const Item: React.FC<{ object: string; label: string; size: number; delay: number }> = ({ object, label, size, delay }) => {
  const { u } = useLayout();
  const t = useEnter(delay);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1.5 * u, opacity: t }}>
      <FluentObject slug={object} size={size} style={{ transform: `scale(${0.6 + 0.4 * t})` }} />
      <FitText text={label} maxWidth={size * 1.4} maxSize={4 * u} weight={700} />
    </div>
  );
};

const LabeledObjectScene: React.FC<Props> = ({ items }) => {
  const { safe, u, aspect } = useLayout();
  const n = items.length;
  const perRow = aspect === '16:9' ? n : Math.min(n, 2);
  const rows = Math.ceil(n / perRow);
  const size = Math.min((safe.w / perRow) * 0.6, (safe.h / rows) * 0.55);
  return (
    <AbsoluteFill>
      <SafeArea>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: `repeat(${perRow}, ${size * 1.5}px)`,
            justifyContent: 'center',
            rowGap: 4 * u,
          }}
        >
          {items.map((it, i) => (
            <Item key={i} object={it.object} label={it.label} size={size} delay={i * 6} />
          ))}
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: LabeledObjectScene,
  meta: {
    name: 'LabeledObjectScene',
    description: 'One to four objects (Fluent icons) with labels, popping in one by one. Use to introduce the things a sentence talks about.',
    aspects: ['16:9', '9:16'],
    exampleProps: {
      items: [
        { object: 'school', label: 'School' },
        { object: 'bus', label: 'Bus' },
        { object: 'house', label: 'Home' },
      ],
    },
  },
});
