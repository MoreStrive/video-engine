import type React from 'react';
import type { z } from 'zod';
import type { Aspect } from './layout';

export type ComponentMeta = {
  name: string;
  /** Tells Claude when to use this component. */
  description: string;
  aspects: Aspect[];
  /** Background-style component that intentionally covers the whole frame. */
  fullBleed?: boolean;
  /** Length of the ComponentPreview composition, default 5 seconds. */
  previewSeconds?: number;
  exampleProps: Record<string, unknown>;
};

export type StyleComponent = {
  meta: ComponentMeta;
  schema: z.ZodTypeAny;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  Component: React.FC<any>;
};

export type PackTokens = { colors: { background: string }; motion: { transitionFrames: number } };

export type StyleThumbnail = {
  schema: z.ZodTypeAny;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  Component: React.FC<any>;
};

export type StylePack = {
  name: string;
  tokens: PackTokens;
  components: Record<string, StyleComponent>;
  thumbnail: StyleThumbnail;
};

export function defineComponent<S extends z.ZodTypeAny>(c: {
  meta: ComponentMeta;
  schema: S;
  Component: React.FC<z.infer<S>>;
}): StyleComponent {
  return c as StyleComponent;
}
