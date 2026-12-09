import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const STUDIO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
export const REPO_ROOT = path.resolve(STUDIO_ROOT, '..');
export const packDir = (style: string) => path.join(STUDIO_ROOT, 'packs', 'styles', style);
export const packAssetsDir = (style: string) => path.join(packDir(style), 'assets');
