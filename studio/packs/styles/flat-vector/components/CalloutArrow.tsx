import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, interpolate, useCurrentFrame } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { useEnter } from '../ui';

const point = z.object({ x: z.number().min(0).max(100), y: z.number().min(0).max(100) });
const schema = z.object({
  /** Point to highlight, percent of the frame. */
  target: point,
  label: z.string().min(1).max(40),
  /** Where the label sits, percent of the frame; default is toward the center. */
  from: point.optional(),
});
type Props = z.infer<typeof schema>;

const CalloutArrow: React.FC<Props> = ({ target, label, from }) => {
  const { width, height, u, safe } = useLayout();
  const frame = useCurrentFrame();
  const appear = useEnter();
  const f = from ?? {
    x: target.x < 50 ? target.x + 22 : target.x - 22,
    y: target.y < 50 ? target.y + 18 : target.y - 18,
  };
  const fontSize = 3.6 * u;
  const boxW = label.length * fontSize * 0.6 + 3 * u;
  const boxH = fontSize + 2 * u;
  const bx = Math.min(Math.max((f.x / 100) * width - boxW / 2, safe.x), safe.x + safe.w - boxW);
  const by = Math.min(Math.max((f.y / 100) * height - boxH / 2, safe.y), safe.y + safe.h - boxH);
  const sx = bx + boxW / 2;
  const sy = by + boxH / 2;
  const tx = (target.x / 100) * width;
  const ty = (target.y / 100) * height;
  const p = interpolate(frame, [6, 24], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const ex = sx + (tx - sx) * p;
  const ey = sy + (ty - sy) * p;
  const angle = (Math.atan2(ty - sy, tx - sx) * 180) / Math.PI;
  const head = 2.4 * u;
  return (
    <AbsoluteFill>
      <svg width={width} height={height} style={{ position: 'absolute', inset: 0 }}>
        <line x1={sx} y1={sy} x2={ex} y2={ey} stroke={tokens.colors.accent} strokeWidth={0.7 * u} strokeLinecap="round" />
        {p > 0.95 ? (
          <polygon
            points={`0,0 ${-head},${-head * 0.6} ${-head},${head * 0.6}`}
            fill={tokens.colors.accent}
            transform={`translate(${tx} ${ty}) rotate(${angle})`}
          />
        ) : null}
        {p > 0.95 ? <circle cx={tx} cy={ty} r={1.2 * u} fill="none" stroke={tokens.colors.accent} strokeWidth={0.5 * u} /> : null}
      </svg>
      <div
        style={{
          position: 'absolute',
          left: bx,
          top: by,
          width: boxW,
          height: boxH,
          opacity: appear,
          transform: `scale(${0.8 + 0.2 * appear})`,
          background: tokens.colors.ink,
          color: tokens.colors.white,
          borderRadius: u,
          fontFamily: tokens.font.family,
          fontWeight: 700,
          fontSize,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          whiteSpace: 'nowrap',
        }}
      >
        {label}
      </div>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: CalloutArrow,
  meta: {
    name: 'CalloutArrow',
    description: 'A label with an arrow drawn to a point on screen (percent coordinates). Use on top of a scene to name a detail.',
    aspects: ['16:9', '9:16'],
    exampleProps: { target: { x: 62, y: 55 }, label: 'Stop arm' },
  },
});
