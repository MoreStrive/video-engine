import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, useEnter } from '../ui';

const schema = z.object({
  title: z.string().max(60).optional(),
  items: z
    .array(z.object({ rank: z.number().int().min(1).max(999), label: z.string().min(1).max(40), value: z.string().max(16).optional() }))
    .min(2)
    .max(10),
});
type Props = z.infer<typeof schema>;
type Item = z.infer<typeof schema>['items'][number];

const Row: React.FC<{ item: Item; y: number; h: number; index: number }> = ({ item, y, h, index }) => {
  const { safe, u } = useLayout();
  const { fps } = useVideoConfig();
  const t = useEnter(Math.round(index * 0.3 * fps));
  const badge = h * 0.7;
  return (
    <div
      style={{
        position: 'absolute',
        left: safe.x,
        top: y,
        width: safe.w,
        height: h * 0.86,
        opacity: t,
        transform: `translateX(${(1 - t) * 8 * u}px)`,
        display: 'flex',
        alignItems: 'center',
        gap: 2 * u,
        background: tokens.colors.white,
        borderRadius: u,
        padding: `0 ${2 * u}px`,
        boxSizing: 'border-box',
        fontFamily: tokens.font.family,
      }}
    >
      <div
        style={{
          width: badge,
          height: badge,
          borderRadius: '50%',
          background: tokens.colors.accent,
          color: tokens.colors.white,
          fontWeight: 900,
          fontSize: badge * 0.45,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
        }}
      >
        {item.rank}
      </div>
      <div style={{ flex: 1, overflow: 'hidden' }}>
        <FitText text={item.label} maxWidth={safe.w * 0.6} maxSize={Math.min(4 * u, h * 0.42)} weight={700} style={{ textAlign: 'left' }} />
      </div>
      {item.value ? (
        <div style={{ fontWeight: 900, fontSize: Math.min(4 * u, h * 0.42), color: tokens.colors.accent2 }}>{item.value}</div>
      ) : null}
    </div>
  );
};

const RankList: React.FC<Props> = ({ title, items }) => {
  const { safe, u } = useLayout();
  const titleH = title ? 8 * u : 0;
  const rowH = Math.min((safe.h - titleH) / items.length, 11 * u);
  const top = safe.y + titleH + (safe.h - titleH - rowH * items.length) / 2;
  return (
    <AbsoluteFill>
      {title ? (
        <div style={{ position: 'absolute', left: safe.x, top: safe.y, width: safe.w }}>
          <FitText text={title} maxWidth={safe.w} maxSize={5 * u} weight={900} />
        </div>
      ) : null}
      {items.map((it, i) => (
        <Row key={i} item={it} index={i} y={top + i * rowH} h={rowH} />
      ))}
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: RankList,
  meta: {
    name: 'RankList',
    description: 'A ranked list of 2 to 10 items with optional values, revealed one row at a time. Use for top-N lists and rankings.',
    aspects: ['16:9', '9:16'],
    exampleProps: {
      title: 'Most common violations',
      items: [
        { rank: 1, label: 'Passing a stopped bus', value: '41%' },
        { rank: 2, label: 'Speeding in school zones', value: '27%' },
        { rank: 3, label: 'Ignoring crossing guards', value: '12%' },
      ],
    },
  },
});
