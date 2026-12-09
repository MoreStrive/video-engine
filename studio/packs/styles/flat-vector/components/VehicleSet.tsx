import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { FluentObject, objectSchema } from '../ui';

const schema = z.object({
  object: objectSchema.default('bus'),
  motion: z.enum(['drive-in', 'drive-through', 'idle']).default('drive-in'),
  size: z.number().min(10).max(70).default(32),
  flip: z.boolean().default(false),
  /** Vertical position of the vehicle's bottom edge, percent of frame height. */
  lane: z.number().min(20).max(100).default(78),
});
type Props = z.infer<typeof schema>;

const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

const VehicleSet: React.FC<Props> = ({ object, motion, size, flip, lane }) => {
  const { width, height, u } = useLayout();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const px = size * u;
  const center = width / 2 - px / 2;
  let x = center;
  if (motion === 'drive-in') {
    x = interpolate(frame, [0, 1.5 * fps], [-px, center], { ...clamp, easing: Easing.out(Easing.cubic) });
  } else if (motion === 'drive-through') {
    x = interpolate(frame, [0, 4 * fps], [-px, width], clamp);
  }
  if (flip) x = width - px - x;
  const bob = Math.sin(frame / 3) * 0.3 * u;
  return (
    <AbsoluteFill>
      <div style={{ position: 'absolute', left: x, top: (lane / 100) * height - px + bob, transform: flip ? 'scaleX(-1)' : undefined }}>
        <FluentObject slug={object} size={px} />
      </div>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: VehicleSet,
  meta: {
    name: 'VehicleSet',
    description: 'A vehicle (any Fluent object) that drives in, drives through or idles on a lane. Pair with BackdropSet street or rail.',
    aspects: ['16:9', '9:16'],
    exampleProps: { object: 'bus', motion: 'idle', size: 32 },
  },
});
