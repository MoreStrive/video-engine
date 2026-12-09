import type { z } from 'zod';
import { zodToJsonSchema } from 'zod-to-json-schema';
import type { Aspect } from '../../core/layout';
import type { StylePack } from '../../core/pack';
import { EpisodeSpecSchema } from '../../core/schema/episode';

export type RegistryEntry = {
  name: string;
  description: string;
  aspects: Aspect[];
  propsSchema: Record<string, unknown>;
  exampleProps: Record<string, unknown>;
};

export function toJsonSchema(schema: z.ZodTypeAny): Record<string, unknown> {
  const js = zodToJsonSchema(schema, { $refStrategy: 'none', target: 'jsonSchema7' }) as Record<string, unknown>;
  delete js.$schema;
  return js;
}

export function buildRegistry(pack: StylePack): { components: RegistryEntry[] } {
  const components = Object.values(pack.components)
    .map((c) => ({
      name: c.meta.name,
      description: c.meta.description,
      aspects: c.meta.aspects,
      propsSchema: toJsonSchema(c.schema),
      exampleProps: c.meta.exampleProps,
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
  return { components };
}

export function buildEpisodeSchema(): Record<string, unknown> {
  return {
    $schema: 'http://json-schema.org/draft-07/schema#',
    title: 'EpisodeSpec',
    ...toJsonSchema(EpisodeSpecSchema),
  };
}
