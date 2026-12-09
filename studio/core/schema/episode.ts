import { z } from 'zod';

const TOL = 0.001;

export const WordSchema = z
  .object({ word: z.string(), start: z.number().min(0), end: z.number().min(0) })
  .refine((w) => w.end >= w.start, { message: 'word end must not be before start' });
export const WordsSchema = z.array(WordSchema);

export const LayerSchema = z.object({
  component: z.string().min(1),
  props: z.record(z.unknown()).default({}),
});

export const TransitionSchema = z.enum(['cut', 'fade', 'slide']);

export const SceneSchema = z
  .object({
    id: z.string().min(1),
    start: z.number().min(0),
    end: z.number().positive(),
    transition: TransitionSchema.default('cut'),
    layers: z.array(LayerSchema).min(1),
  })
  .refine((s) => s.end > s.start, { message: 'scene end must be greater than start' });

export const ChapterSchema = z.object({
  title: z.string().min(1).max(60),
  start: z.number().min(0),
});

export const EpisodeSpecSchema = z
  .object({
    version: z.literal(1),
    style: z.string().min(1),
    fps: z.literal(30),
    audio: z.object({
      narration: z.string().min(1),
      words: z.string().min(1),
      music: z.string().min(1).optional(),
    }),
    chapters: z.array(ChapterSchema).default([]),
    captions: z.boolean().default(true),
    duration: z.number().positive(),
    scenes: z.array(SceneSchema).min(1),
  })
  .superRefine((spec, ctx) => {
    const add = (path: (string | number)[], message: string) =>
      ctx.addIssue({ code: z.ZodIssueCode.custom, path, message });
    const s = spec.scenes;
    if (Math.abs(s[0].start) > TOL) add(['scenes', 0, 'start'], 'first scene must start at 0');
    for (let i = 1; i < s.length; i++) {
      if (Math.abs(s[i].start - s[i - 1].end) > TOL) {
        add(['scenes', i, 'start'], `scene must start where scene ${i - 1} ends (${s[i - 1].end})`);
      }
    }
    if (Math.abs(s[s.length - 1].end - spec.duration) > TOL) {
      add(['scenes', s.length - 1, 'end'], 'last scene must end at duration');
    }
    const ids = new Set<string>();
    s.forEach((sc, i) => {
      if (sc.end - sc.start < 0.1 - TOL) add(['scenes', i], 'scene must last at least 0.1s');
      if (ids.has(sc.id)) add(['scenes', i, 'id'], `duplicate scene id "${sc.id}"`);
      ids.add(sc.id);
    });
    spec.chapters.forEach((c, i) => {
      if (i === 0 && Math.abs(c.start) > TOL) add(['chapters', 0, 'start'], 'first chapter must start at 0');
      if (i > 0 && c.start <= spec.chapters[i - 1].start) add(['chapters', i, 'start'], 'chapters must be in increasing order');
      if (c.start >= spec.duration) add(['chapters', i, 'start'], 'chapter starts after the end');
    });
  });

export type EpisodeSpec = z.infer<typeof EpisodeSpecSchema>;
export type Scene = z.infer<typeof SceneSchema>;
export type Layer = z.infer<typeof LayerSchema>;
export type Transition = z.infer<typeof TransitionSchema>;
