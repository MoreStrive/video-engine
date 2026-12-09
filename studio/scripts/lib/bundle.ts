import path from 'node:path';
import { bundle } from '@remotion/bundler';
import { STUDIO_ROOT } from './paths';

export async function bundleStudio(publicDir: string): Promise<string> {
  return bundle({ entryPoint: path.join(STUDIO_ROOT, 'src', 'index.ts'), publicDir, onProgress: () => undefined });
}
