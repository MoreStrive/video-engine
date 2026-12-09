import type { StylePack } from './pack';
import type { EpisodeSpec } from './schema/episode';

export function validateEpisode(spec: EpisodeSpec, pack: StylePack): string[] {
  const errors: string[] = [];
  if (spec.style !== pack.name) errors.push(`episode style "${spec.style}" does not match pack "${pack.name}"`);
  for (const scene of spec.scenes) {
    scene.layers.forEach((layer, i) => {
      const c = pack.components[layer.component];
      if (!c) {
        errors.push(`scene ${scene.id} layer ${i}: unknown component "${layer.component}"`);
        return;
      }
      const r = c.schema.safeParse(layer.props);
      if (!r.success) {
        const detail = r.error.issues.map((x) => `${x.path.join('.') || '(root)'}: ${x.message}`).join('; ');
        errors.push(`scene ${scene.id} layer ${i} (${layer.component}): ${detail}`);
      }
    });
  }
  return errors;
}
