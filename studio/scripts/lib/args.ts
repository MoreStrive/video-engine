export type RenderArgs = {
  episode: string;
  short?: [number, number];
  hook?: string;
  thumbnail?: string;
  contactSheet: boolean;
  out?: string;
  concurrency?: number;
};

const USAGE =
  'usage: render <episode.json> [--short <start>-<end>] [--hook "text"] [--thumbnail <thumb.json>] [--contact-sheet] [--out <file>] [--concurrency <n>]';

export function parseRenderArgs(argv: string[]): RenderArgs {
  const args: RenderArgs = { episode: '', contactSheet: false };
  const value = (i: number, flag: string) => {
    const v = argv[i + 1];
    if (v === undefined || v.startsWith('--')) throw new Error(`${flag} needs a value`);
    return v;
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--short') {
      const m = value(i++, a).match(/^(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)$/);
      const range = m ? ([Number(m[1]), Number(m[2])] as [number, number]) : null;
      if (!range || !(range[1] > range[0])) throw new Error('--short must look like 6-37.5 with end > start');
      args.short = range;
    } else if (a === '--hook') args.hook = value(i++, a);
    else if (a === '--thumbnail') args.thumbnail = value(i++, a);
    else if (a === '--contact-sheet') args.contactSheet = true;
    else if (a === '--out') args.out = value(i++, a);
    else if (a === '--concurrency') {
      const n = Number(value(i++, a));
      if (!Number.isInteger(n) || n < 1) throw new Error('--concurrency must be a positive integer');
      args.concurrency = n;
    } else if (a.startsWith('--')) throw new Error(`unknown option ${a}`);
    else if (!args.episode) args.episode = a;
    else throw new Error(USAGE);
  }
  if (!args.episode) throw new Error(USAGE);
  const modes = [args.short, args.thumbnail, args.contactSheet || undefined].filter(Boolean).length;
  if (modes > 1) throw new Error('use only one of --short, --thumbnail, --contact-sheet');
  return args;
}
