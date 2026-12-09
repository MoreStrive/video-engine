import React, { createContext, useContext, useMemo } from 'react';
import { useVideoConfig } from 'remotion';
import { makeLayout, type Layout } from './layout';

const LayoutCtx = createContext<Layout | null>(null);

export const LayoutProvider: React.FC<{ width: number; height: number; children: React.ReactNode }> = ({
  width,
  height,
  children,
}) => {
  const value = useMemo(() => makeLayout(width, height), [width, height]);
  return <LayoutCtx.Provider value={value}>{children}</LayoutCtx.Provider>;
};

/** Layout of the box a component draws in: the frame, or an override such as FallbackFrame. */
export function useLayout(): Layout {
  const override = useContext(LayoutCtx);
  const { width, height } = useVideoConfig();
  return override ?? makeLayout(width, height);
}
