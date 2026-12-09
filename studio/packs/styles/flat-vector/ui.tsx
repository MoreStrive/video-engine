import React from 'react';
import { z } from 'zod';
import { Img, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { fitText } from '@remotion/layout-utils';
import { useLayout } from '../../../core/layout-context';
import manifest from './assets/fluent/manifest.json';
import { tokens } from './tokens';

export const OBJECT_SLUGS = manifest.objects.map((o) => o.slug) as [string, ...string[]];
export const objectSchema = z.enum(OBJECT_SLUGS);
export const hexColor = z.string().regex(/^#[0-9a-fA-F]{6}$/);

/** 0 → 1 spring that starts after `delay` frames. */
export function useEnter(delay = 0, durationInFrames: number = tokens.motion.enterFrames): number {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - delay, fps, config: { damping: 200 }, durationInFrames });
}

export const SafeArea: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => {
  const { safe } = useLayout();
  return (
    <div
      style={{
        position: 'absolute',
        left: safe.x,
        top: safe.y,
        width: safe.w,
        height: safe.h,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/** Single-line text that shrinks to fit `maxWidth`. `measure` sizes by another string (e.g. a final counter value). */
export const FitText: React.FC<{
  text: string;
  maxWidth: number;
  maxSize: number;
  weight?: 400 | 700 | 900;
  color?: string;
  measure?: string;
  style?: React.CSSProperties;
}> = ({ text, maxWidth, maxSize, weight = 700, color = tokens.colors.ink, measure, style }) => {
  const { fontSize } = fitText({
    text: measure ?? text,
    withinWidth: maxWidth,
    fontFamily: tokens.font.family,
    fontWeight: weight,
  });
  return (
    <div
      style={{
        fontFamily: tokens.font.family,
        fontWeight: weight,
        fontSize: Math.min(maxSize, fontSize),
        color,
        whiteSpace: 'nowrap',
        lineHeight: 1.1,
        textAlign: 'center',
        ...style,
      }}
    >
      {text}
    </div>
  );
};

export const FluentObject: React.FC<{ slug: string; size: number; style?: React.CSSProperties }> = ({
  slug,
  size,
  style,
}) => (
  <Img
    src={staticFile(`pack/fluent/${slug}.svg`)}
    style={{ width: size, height: size, objectFit: 'contain', ...style }}
  />
);
