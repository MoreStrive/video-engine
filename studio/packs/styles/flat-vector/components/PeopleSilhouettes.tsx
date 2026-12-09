import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, random } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { hexColor, useEnter } from '../ui';

const schema = z.object({
  count: z.number().int().min(1).max(30).default(5),
  arrangement: z.enum(['row', 'crowd']).default('row'),
  color: hexColor.optional(),
  /** Index of one person drawn in the accent color. */
  highlight: z.number().int().min(0).max(29).optional(),
});
type Props = z.infer<typeof schema>;

const Person: React.FC<{ x: number; y: number; h: number; fill: string; opacity: number; delay: number }> = ({
  x,
  y,
  h,
  fill,
  opacity,
  delay,
}) => {
  const t = useEnter(delay);
  const w = h * 0.4;
  return (
    <svg
      viewBox="0 0 40 100"
      width={w}
      height={h}
      style={{ position: 'absolute', left: x, top: y, opacity: opacity * t, transformOrigin: '50% 100%', transform: `scale(${0.8 + 0.2 * t})` }}
    >
      <circle cx={20} cy={14} r={11} fill={fill} />
      <path d="M4 100 L4 46 Q4 30 20 30 Q36 30 36 46 L36 100 Z" fill={fill} />
    </svg>
  );
};

const PeopleSilhouettes: React.FC<Props> = ({ count, arrangement, color, highlight }) => {
  const { safe } = useLayout();
  const base = color ?? tokens.colors.ink;
  const bottom = safe.y + safe.h;
  const people = Array.from({ length: count }, (_, i) => {
    if (arrangement === 'row') {
      const h = Math.min(safe.h * 0.45, (safe.w / count) * 2.2);
      const slot = safe.w / count;
      return { i, x: safe.x + slot * (i + 0.5) - h * 0.2, y: bottom - h, h, depth: 1 };
    }
    const rx = random(`crowd-x-${i}`);
    const ry = random(`crowd-y-${i}`);
    const depth = 0.6 + 0.4 * ry;
    const h = safe.h * 0.35 * depth;
    return { i, x: safe.x + rx * (safe.w - h * 0.4), y: bottom - h - (1 - ry) * safe.h * 0.3, h, depth };
  }).sort((a, b) => a.depth - b.depth);
  return (
    <AbsoluteFill>
      {people.map((p) => (
        <Person
          key={p.i}
          x={p.x}
          y={p.y}
          h={p.h}
          fill={p.i === highlight ? tokens.colors.accent : base}
          opacity={0.55 + 0.45 * p.depth}
          delay={p.i * 2}
        />
      ))}
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: PeopleSilhouettes,
  meta: {
    name: 'PeopleSilhouettes',
    description: 'Simple people silhouettes in a row or a crowd; one can be highlighted. Use for "people", "workers", "passengers", statistics about groups.',
    aspects: ['16:9', '9:16'],
    exampleProps: { count: 7, arrangement: 'row', highlight: 3 },
  },
});
