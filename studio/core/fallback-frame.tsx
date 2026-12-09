import React from 'react';
import { AbsoluteFill, useVideoConfig } from 'remotion';
import { LayoutProvider } from './layout-context';

const Box: React.FC<{ w: number; h: number; children: React.ReactNode }> = ({ w, h, children }) => (
  <div style={{ position: 'relative', width: w, height: h, overflow: 'hidden' }}>
    <LayoutProvider width={w} height={h}>
      {children}
    </LayoutProvider>
  </div>
);

/** Shows a 16:9-only layer inside a vertical frame: blurred enlarged copy behind, sharp copy centered. */
export const FallbackFrame: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { width, height } = useVideoConfig();
  const w = width;
  const h = Math.round((width * 9) / 16);
  const bgScale = (height / h) * 1.1;
  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <AbsoluteFill
        style={{ justifyContent: 'center', alignItems: 'center', filter: 'blur(28px) brightness(0.85)', transform: `scale(${bgScale})` }}
      >
        <Box w={w} h={h}>{children}</Box>
      </AbsoluteFill>
      <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center' }}>
        <Box w={w} h={h}>{children}</Box>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
