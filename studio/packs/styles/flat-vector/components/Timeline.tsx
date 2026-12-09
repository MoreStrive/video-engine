import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { useEnter } from '../ui';

const schema = z.object({
  events: z.array(z.object({ year: z.string().min(1).max(12), label: z.string().min(1).max(40) })).min(2).max(8),
});
type Props = z.infer<typeof schema>;

const Event: React.FC<{ x: number; y: number; year: string; label: string; index: number; vertical: boolean; n: number }> = ({
  n,
  x,
  y,
  year,
  label,
  index,
  vertical,
}) => {
  const { u, safe, height } = useLayout();
  const { fps } = useVideoConfig();
  const t = useEnter(Math.round(0.5 * fps + index * 0.5 * fps));
  const above = !vertical && index % 2 === 0;
  const boxW = vertical ? Math.max(1, safe.x + safe.w - (x + 3 * u)) : Math.min(22 * u, (safe.w / n) * 0.95);
  const boxLeft = vertical ? x + 3 * u : Math.min(Math.max(x - boxW / 2, safe.x), safe.x + safe.w - boxW);
  const textStyle: React.CSSProperties = {
    position: 'absolute',
    fontFamily: tokens.font.family,
    color: tokens.colors.ink,
    opacity: t,
    width: boxW,
    textAlign: vertical ? 'left' : 'center',
    left: boxLeft,
    ...(above ? { bottom: height - (y - 3 * u) } : { top: vertical ? y - 3.2 * u : y + 3 * u }),
  };
  return (
    <>
      <div
        style={{
          position: 'absolute',
          left: x - 1.4 * u,
          top: y - 1.4 * u,
          width: 2.8 * u,
          height: 2.8 * u,
          borderRadius: '50%',
          background: tokens.colors.accent,
          transform: `scale(${t})`,
        }}
      />
      <div style={textStyle}>
        <div style={{ fontWeight: 900, fontSize: 4 * u }}>{year}</div>
        <div style={{ fontWeight: 400, fontSize: 2.6 * u, lineHeight: 1.2 }}>{label}</div>
      </div>
    </>
  );
};

const Timeline: React.FC<Props> = ({ events }) => {
  const { safe, u, aspect } = useLayout();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = interpolate(frame, [0, 0.8 * fps], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const vertical = aspect === '9:16';
  const n = events.length;
  const lineX = safe.x + safe.w * 0.15;
  const lineY = safe.y + safe.h / 2;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: 'absolute',
          background: tokens.colors.ink,
          left: vertical ? lineX - 0.25 * u : safe.x,
          top: vertical ? safe.y : lineY - 0.25 * u,
          width: vertical ? 0.5 * u : safe.w * p,
          height: vertical ? safe.h * p : 0.5 * u,
          borderRadius: u,
        }}
      />
      {events.map((e, i) => {
        const along = (i + 0.5) / n;
        return (
          <Event
            key={i}
            index={i}
            n={n}
            vertical={vertical}
            year={e.year}
            label={e.label}
            x={vertical ? lineX : safe.x + safe.w * along}
            y={vertical ? safe.y + safe.h * along : lineY}
          />
        );
      })}
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: Timeline,
  meta: {
    name: 'Timeline',
    description: 'Two to eight dated events revealed along a line (horizontal in 16:9, vertical in 9:16). Use for history and sequences of laws or events.',
    aspects: ['16:9', '9:16'],
    exampleProps: {
      events: [
        { year: '1939', label: 'National Chrome Yellow' },
        { year: '1974', label: 'Federal safety standards' },
        { year: '1977', label: 'Crash tests required' },
        { year: '2024', label: 'Electric fleets' },
      ],
    },
  },
});
