import path from 'node:path';
import { STUDIO_ROOT } from './lib/paths';
import { preparePublicDir } from './lib/public-dir';
import { FIXTURE_DIR } from './make-fixture';

const out = preparePublicDir({
  style: 'flat-vector',
  episodeDir: FIXTURE_DIR,
  episodeFiles: ['voice/narration.wav', 'music/bed.wav'],
  outDir: path.join(STUDIO_ROOT, 'out', 'public'),
});
console.log(`preview public dir ready: ${path.relative(STUDIO_ROOT, out)}`);
