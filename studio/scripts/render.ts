import dns from 'node:dns';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';
import { getPack } from '../core/packs';
import { EpisodeSpecSchema, WordsSchema } from '../core/schema/episode';
import { validateEpisode } from '../core/validate';
import { parseRenderArgs, type RenderArgs } from './lib/args';
import { bundleStudio } from './lib/bundle';
import { probe } from './lib/ffprobe';
import { preparePublicDir } from './lib/public-dir';

// Remotion's render server binds 127.0.0.1, but Node downloads audio from "http://localhost:<port>".
// On machines where localhost resolves only to ::1 that download is refused, so pin localhost to IPv4.
const originalLookup = dns.lookup;
(dns as { lookup: unknown }).lookup = (hostname: string, options: unknown, callback?: unknown) => {
  const host = hostname === 'localhost' ? '127.0.0.1' : hostname;
  return (originalLookup as (...a: unknown[]) => unknown)(host, options, callback);
};

export type RenderResult = { output: string; bundleSeconds: number; renderSeconds: number };

const TOLERANCE = 0.5;
const readJson = (file: string) => JSON.parse(fs.readFileSync(file, 'utf8'));
const seconds = (start: number) => (performance.now() - start) / 1000;

export async function runRender(args: RenderArgs, log: (msg: string) => void = console.log): Promise<RenderResult> {
  const episodePath = path.resolve(args.episode);
  const episodeDir = path.dirname(episodePath);
  const spec = EpisodeSpecSchema.parse(readJson(episodePath));
  const words = WordsSchema.parse(readJson(path.join(episodeDir, spec.audio.words)));
  const errors = validateEpisode(spec, getPack(spec.style));
  if (errors.length) throw new Error(`invalid episode:\n${errors.join('\n')}`);
  if (args.short && args.short[1] > spec.duration + 1e-6) {
    throw new Error(`--short ends at ${args.short[1]}s but the episode lasts ${spec.duration}s`);
  }

  const narration = probe(path.join(episodeDir, spec.audio.narration));
  if (Math.abs(narration.duration - spec.duration) > TOLERANCE) {
    throw new Error(`narration lasts ${narration.duration}s but episode.json says ${spec.duration}s`);
  }

  const media = [spec.audio.narration, ...(spec.audio.music ? [spec.audio.music] : [])];
  const publicDir = preparePublicDir({ style: spec.style, episodeDir, episodeFiles: media });
  try {
    let t = performance.now();
    log('bundling...');
    const serveUrl = await bundleStudio(publicDir);
    const bundleSeconds = seconds(t);
    t = performance.now();

    if (args.thumbnail) {
      const inputProps = { style: spec.style, props: readJson(path.resolve(args.thumbnail)) };
      const output = path.resolve(args.out ?? path.join(episodeDir, 'thumbnail.png'));
      const composition = await selectComposition({ serveUrl, id: 'Thumbnail', inputProps });
      await renderStill({ composition, serveUrl, output, inputProps, imageFormat: 'png' });
      return { output, bundleSeconds, renderSeconds: seconds(t) };
    }
    if (args.contactSheet) {
      const inputProps = { spec, words };
      const output = path.resolve(args.out ?? path.join(episodeDir, 'contact-sheet.png'));
      const composition = await selectComposition({ serveUrl, id: 'ContactSheet', inputProps });
      await renderStill({ composition, serveUrl, output, inputProps, imageFormat: 'png' });
      return { output, bundleSeconds, renderSeconds: seconds(t) };
    }

    const isShort = Boolean(args.short);
    const id = isShort ? 'Short' : 'Episode';
    const inputProps = isShort ? { spec, words, range: args.short!, hook: args.hook } : { spec, words };
    const expected = isShort ? args.short![1] - args.short![0] : spec.duration;
    const size = isShort ? { width: 1080, height: 1920 } : { width: 1920, height: 1080 };
    const output = path.resolve(
      args.out ??
        (isShort
          ? path.join(episodeDir, 'shorts', `short_${args.short![0]}-${args.short![1]}.mp4`)
          : path.join(episodeDir, 'renders', 'long.mp4')),
    );
    fs.mkdirSync(path.dirname(output), { recursive: true });
    const composition = await selectComposition({ serveUrl, id, inputProps });
    let lastLogged = -1;
    await renderMedia({
      composition,
      serveUrl,
      codec: 'h264',
      crf: 20,
      outputLocation: output,
      inputProps,
      concurrency: args.concurrency ?? null,
      onProgress: ({ progress }) => {
        const pct = Math.floor(progress * 10) * 10;
        if (pct !== lastLogged) {
          lastLogged = pct;
          log(`render ${pct}%`);
        }
      },
    });
    const renderSeconds = seconds(t);

    const result = probe(output);
    if (Math.abs(result.duration - expected) > TOLERANCE) {
      throw new Error(`rendered ${result.duration}s, expected ${expected}s (±${TOLERANCE}s)`);
    }
    if (result.width !== size.width || result.height !== size.height) {
      throw new Error(`rendered ${result.width}x${result.height}, expected ${size.width}x${size.height}`);
    }
    return { output, bundleSeconds, renderSeconds };
  } finally {
    fs.rmSync(publicDir, { recursive: true, force: true });
  }
}

async function main() {
  try {
    const result = await runRender(parseRenderArgs(process.argv.slice(2)));
    console.log(`OK: ${result.output} (bundle ${result.bundleSeconds.toFixed(1)}s, render ${result.renderSeconds.toFixed(1)}s)`);
  } catch (e) {
    console.error(e instanceof Error ? e.message : e);
    process.exit(1);
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) void main();
