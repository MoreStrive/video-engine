import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, FluentObject, objectSchema, useEnter } from '../ui';

const side = z.object({
  title: z.string().min(1).max(30),
  object: objectSchema.optional(),
  points: z.array(z.string().min(1).max(50)).max(4).default([]),
});
const schema = z.object({ left: side, right: side });
type Props = z.infer<typeof schema>;
type Side = z.infer<typeof side>;

const Column: React.FC<{ data: Side; box: { x: number; y: number; w: number; h: number }; fromLeft: boolean; delay: number }> = ({
  data,
  box,
  fromLeft,
  delay,
}) => {
  const { u } = useLayout();
  const t = useEnter(delay);
  return (
    <div
      style={{
        position: 'absolute',
        left: box.x,
        top: box.y,
        width: box.w,
        height: box.h,
        opacity: t,
        transform: `translateX(${(1 - t) * (fromLeft ? -6 : 6) * u}px)`,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 1.6 * u,
        background: tokens.colors.white,
        borderRadius: 2 * u,
        overflow: 'hidden',
        boxSizing: 'border-box',
        padding: u,
      }}
    >
      {data.object ? <FluentObject slug={data.object} size={Math.min(14 * u, box.h * 0.3)} /> : null}
      <FitText text={data.title} maxWidth={box.w * 0.85} maxSize={5 * u} weight={900} />
      {data.points.map((pt, i) => (
        <div
          key={i}
          style={{
            fontFamily: tokens.font.family,
            fontSize: Math.min(2.8 * u, box.h / 14),
            color: tokens.colors.ink,
            maxWidth: box.w * 0.85,
            textAlign: 'center',
          }}
        >
          {pt}
        </div>
      ))}
    </div>
  );
};

const Comparison: React.FC<Props> = ({ left, right }) => {
  const { safe, u, aspect } = useLayout();
  const vs = useEnter(12);
  const gap = 6 * u;
  const horizontal = aspect === '16:9';
  const a = horizontal
    ? { x: safe.x, y: safe.y, w: (safe.w - gap) / 2, h: safe.h }
    : { x: safe.x, y: safe.y, w: safe.w, h: (safe.h - gap) / 2 };
  const b = horizontal ? { ...a, x: safe.x + a.w + gap } : { ...a, y: safe.y + a.h + gap };
  const cx = horizontal ? safe.x + safe.w / 2 : safe.x + safe.w / 2;
  const cy = horizontal ? safe.y + safe.h / 2 : safe.y + a.h + gap / 2;
  const d = 9 * u;
  return (
    <AbsoluteFill>
      <Column data={left} box={a} fromLeft delay={0} />
      <Column data={right} box={b} fromLeft={false} delay={6} />
      <div
        style={{
          position: 'absolute',
          left: cx - d / 2,
          top: cy - d / 2,
          width: d,
          height: d,
          borderRadius: '50%',
          background: tokens.colors.accent,
          color: tokens.colors.white,
          fontFamily: tokens.font.family,
          fontWeight: 900,
          fontSize: 3.6 * u,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          transform: `scale(${vs})`,
        }}
      >
        VS
      </div>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: Comparison,
  meta: {
    name: 'Comparison',
    description: 'Two sides compared, each with a title, an optional object and up to four short points. Use for "X vs Y" and before/after.',
    aspects: ['16:9', '9:16'],
    exampleProps: {
      left: { title: 'School bus', object: 'bus', points: ['Built like a tank', 'Strict inspections'] },
      right: { title: 'Family car', object: 'automobile', points: ['Seatbelts', 'Crumple zones'] },
    },
  },
});
