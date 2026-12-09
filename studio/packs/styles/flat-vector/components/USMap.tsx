import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import map from '../assets/maps/us-states.json';
import { tokens } from '../tokens';
import { hexColor } from '../ui';

const CODES = map.states.map((s) => s.code) as [string, ...string[]];
const stateCode = z.enum(CODES);

const schema = z.object({
  highlight: z.array(stateCode).max(51).default([]),
  labels: z.array(z.object({ state: stateCode, text: z.string().min(1).max(24) })).max(8).default([]),
  mode: z.enum(['fill', 'pulse']).default('fill'),
  color: hexColor.optional(),
});
type Props = z.infer<typeof schema>;

const USMap: React.FC<Props> = ({ highlight, labels, mode, color }) => {
  const { safe, u } = useLayout();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const scale = Math.min(safe.w / map.width, safe.h / map.height) * 0.95;
  const w = map.width * scale;
  const h = map.height * scale;
  const fill = color ?? tokens.colors.accent;
  const order = new Map(highlight.map((c, i) => [c, i]));
  const byCode = new Map(map.states.map((s) => [s.code, s]));
  const pulse = 1.5 + Math.sin(frame / 6) * 1.2;
  return (
    <AbsoluteFill>
      <svg
        viewBox={`0 0 ${map.width} ${map.height}`}
        width={w}
        height={h}
        style={{ position: 'absolute', left: safe.x + (safe.w - w) / 2, top: safe.y + (safe.h - h) / 2 }}
      >
        {map.states.map((s) => {
          const idx = order.get(s.code);
          const t = idx === undefined ? 0 : spring({ frame: frame - 6 - idx * 3, fps, config: { damping: 200 } });
          return (
            <g key={s.code}>
              <path d={s.d} fill={tokens.colors.landBase} stroke={tokens.colors.white} strokeWidth={0.8} />
              {idx !== undefined ? (
                <path
                  d={s.d}
                  fill={fill}
                  opacity={t}
                  stroke={mode === 'pulse' ? tokens.colors.ink : tokens.colors.white}
                  strokeWidth={mode === 'pulse' ? pulse : 0.8}
                />
              ) : null}
            </g>
          );
        })}
        {labels.map((l, i) => {
          const s = byCode.get(l.state);
          if (!s) return null;
          const t = spring({ frame: frame - 14 - i * 4, fps, config: { damping: 200 } });
          return (
            <text
              key={i}
              x={s.cx}
              y={s.cy}
              textAnchor="middle"
              dominantBaseline="middle"
              opacity={t}
              fontFamily={tokens.font.family}
              fontWeight={900}
              fontSize={(3 * u) / scale}
              fill={tokens.colors.ink}
              stroke={tokens.colors.white}
              strokeWidth={(0.6 * u) / scale}
              paintOrder="stroke"
            >
              {l.text}
            </text>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: USMap,
  meta: {
    name: 'USMap',
    description: 'Map of the 50 US states plus DC. Highlight states by postal code (e.g. "TX") and add short labels. Use for anything about states or regions.',
    aspects: ['16:9', '9:16'],
    exampleProps: { highlight: ['NY', 'CA', 'TX'], labels: [{ state: 'TX', text: 'Strictest fines' }], mode: 'fill' },
  },
});
