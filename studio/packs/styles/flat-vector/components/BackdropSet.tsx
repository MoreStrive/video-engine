import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, random, useCurrentFrame } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { tokens } from '../tokens';

const schema = z.object({ scene: z.enum(['street', 'interior', 'sky', 'sea', 'rail']).default('street') });
type Props = z.infer<typeof schema>;

const W = 1600;
const H = 900;
const c = tokens.colors;

const Street: React.FC<{ frame: number }> = ({ frame }) => {
  const shades = ['#D9CFC1', '#CBBFAF', '#E5DCCF'];
  const dashOffset = (frame * 4) % 160;
  return (
    <>
      <rect width={W} height={H} fill={c.sky} />
      {Array.from({ length: 13 }, (_, i) => {
        const w = 110 + random(`street-w-${i}`) * 60;
        const h = 220 + random(`street-h-${i}`) * 300;
        const x = i * 130 - 30;
        const y = 620 - h;
        return (
          <g key={i}>
            <rect x={x} y={y} width={w} height={h} fill={shades[i % 3]} />
            {Array.from({ length: Math.floor(h / 70) }, (_, r) => (
              <g key={r} opacity={0.7}>
                <rect x={x + 18} y={y + 24 + r * 70} width={26} height={34} fill={c.white} />
                <rect x={x + w - 44} y={y + 24 + r * 70} width={26} height={34} fill={c.white} />
              </g>
            ))}
          </g>
        );
      })}
      <rect y={620} width={W} height={24} fill="#BDB3A6" />
      <rect y={644} width={W} height={H - 644} fill={c.road} />
      {Array.from({ length: 12 }, (_, k) => (
        <rect key={k} x={k * 160 - dashOffset} y={762} width={80} height={10} fill={c.white} opacity={0.85} />
      ))}
    </>
  );
};

const Interior: React.FC<{ frame: number }> = () => (
  <>
    <rect width={W} height={H} fill="#EFE3CF" />
    <rect y={640} width={W} height={H - 640} fill="#C79A6B" />
    <rect y={628} width={W} height={14} fill="#A77B50" />
    <rect x={1080} y={150} width={340} height={280} fill={c.sky} stroke={c.white} strokeWidth={14} />
    <line x1={1250} y1={150} x2={1250} y2={430} stroke={c.white} strokeWidth={10} />
    <rect x={240} y={200} width={220} height={160} fill={c.accent2} opacity={0.35} stroke="#A77B50" strokeWidth={10} />
    <rect x={560} y={520} width={420} height={120} rx={18} fill={c.accent} opacity={0.85} />
  </>
);

const Sky: React.FC<{ frame: number }> = ({ frame }) => (
  <>
    <rect width={W} height={H} fill={c.sky} />
    <circle cx={1320} cy={180} r={80} fill="#FFE08A" />
    {Array.from({ length: 6 }, (_, i) => {
      const speed = 0.4 + random(`cloud-s-${i}`) * 0.6;
      const x = ((random(`cloud-x-${i}`) * 1900 + frame * speed) % 1900) - 150;
      const y = 80 + random(`cloud-y-${i}`) * 420;
      const s = 0.7 + random(`cloud-k-${i}`) * 0.6;
      return (
        <g key={i} transform={`translate(${x} ${y}) scale(${s})`} fill={c.white}>
          <ellipse cx={0} cy={20} rx={90} ry={34} />
          <ellipse cx={-40} cy={10} rx={50} ry={36} />
          <ellipse cx={35} cy={0} rx={55} ry={44} />
        </g>
      );
    })}
  </>
);

const Sea: React.FC<{ frame: number }> = ({ frame }) => (
  <>
    <rect width={W} height={H} fill={c.sky} />
    <rect y={480} width={W} height={H - 480} fill={c.water} />
    {[0, 1, 2].map((k) => {
      const y = 540 + k * 120;
      let d = `M0 ${y}`;
      for (let x = 40; x <= W; x += 40) d += ` L${x} ${(y + Math.sin(x / 90 + frame / 12 + k) * 10).toFixed(1)}`;
      return <path key={k} d={d} stroke={c.white} strokeWidth={6} fill="none" opacity={0.5} />;
    })}
  </>
);

const Rail: React.FC<{ frame: number }> = ({ frame }) => (
  <>
    <rect width={W} height={H} fill={c.sky} />
    <rect y={600} width={W} height={H - 600} fill="#B9C98A" />
    <rect y={690} width={W} height={130} fill="#8E8A84" />
    {Array.from({ length: 29 }, (_, k) => (
      <rect key={k} x={k * 60 - ((frame * 6) % 60)} y={700} width={22} height={110} fill="#6E5A44" />
    ))}
    <rect y={715} width={W} height={10} fill="#5B5B63" />
    <rect y={785} width={W} height={10} fill="#5B5B63" />
  </>
);

const SCENES = { street: Street, interior: Interior, sky: Sky, sea: Sea, rail: Rail } as const;

const BackdropSet: React.FC<Props> = ({ scene }) => {
  const frame = useCurrentFrame();
  const Scene = SCENES[scene];
  return (
    <AbsoluteFill>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" height="100%" preserveAspectRatio="xMidYMax slice">
        <Scene frame={frame} />
      </svg>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: BackdropSet,
  meta: {
    name: 'BackdropSet',
    description: 'Full-frame flat background: street, interior, sky, sea or rail. Put it as the first layer, then objects on top.',
    aspects: ['16:9', '9:16'],
    fullBleed: true,
    exampleProps: { scene: 'street' },
  },
});
