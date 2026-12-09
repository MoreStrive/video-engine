# Remotion Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dựng `studio/`: composition Episode/Short/Thumbnail/ContactSheet, Style Pack `flat-vector` 14 component, `check-component`, lệnh render có kiểm tra ffprobe, và đo tốc độ render trên laptop.

**Architecture:** Studio là nguồn sự thật: mỗi component khai báo `meta` + `schema` (zod) trong file của nó; `build-registry` sinh `registry.json` và `episode.schema.json` cho backend. Hàm thuần (thời gian, cắt cảnh, phụ đề, kiểm tra episode) nằm trong `core/` và có test vitest; phần hình ảnh được kiểm tra bằng `check-component` (render ảnh tĩnh, kiểm tra pixel, so snapshot). Render chạy qua script Node dùng `@remotion/bundler` + `@remotion/renderer`.

**Tech Stack:** Node 22, TypeScript (strict), Remotion 4.x, React 19, zod 3 + zod-to-json-schema, @remotion/transitions, @remotion/layout-utils, @remotion/fonts, d3-geo + topojson-client + us-atlas, vitest, tsx, pngjs + pixelmatch.

**Spec:** `docs/superpowers/specs/2026-12-09-remotion-studio-design.md` (spec gốc: `docs/superpowers/specs/2026-12-08-video-engine-design.md`).

**Nhánh:** làm trên `feat/remotion-studio` (đã tạo từ `master`). Mọi lệnh chạy trong `studio/` trừ khi ghi khác. Shell là Git Bash trên Windows.

## Global Constraints

- Code và comment bằng tiếng Anh; README và tài liệu bằng tiếng Việt.
- Mọi gói `remotion` và `@remotion/*` cùng **một** phiên bản chính xác (`--save-exact`); `npx remotion versions` không báo lệch.
- zod **3.x** (không dùng zod 4) vì `zod-to-json-schema`.
- Chuyển động chỉ phụ thuộc số khung hình; ngẫu nhiên dùng `random(seed)` của Remotion; không gọi mạng khi render; tài nguyên qua `staticFile()`.
- Component lấy kích thước qua `useLayout()` (đơn vị `u` = 1% cạnh ngắn, vùng `safe`), không dùng `useVideoConfig().width/height` trực tiếp.
- Đường dẫn public lúc render: tài nguyên pack ở `pack/...`, media episode ở `episode/<đường dẫn tương đối trong episode.json>`.
- `registry.json` chỉ có khóa `components`, mỗi phần tử chỉ có đúng 5 khóa `name`, `description`, `aspects`, `propsSchema`, `exampleProps` (backend `RegistryEntry` cấm khóa lạ). `fullBleed`, `previewSeconds` chỉ sống trong TypeScript.
- Trên Windows, `spawnSync` gọi `npx` phải có `shell: true` và bọc đường dẫn file trong ngoặc kép.
- Nếu API Remotion của phiên bản cài đặt khác với code trong kế hoạch (ví dụ `startFrom` đổi tên `trimBefore`), sửa theo type trong `node_modules` và ghi lại trong báo cáo task.
- Mỗi commit kết thúc bằng dòng: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`

## Bản đồ file

| File | Trách nhiệm |
|---|---|
| `studio/core/timing.ts` | `Word`, `secToFrames`, `musicVolumeAt` |
| `studio/core/layout.ts` | `Aspect`, `Rect`, `Layout`, `makeLayout`, `ASPECT_SIZE` |
| `studio/core/layout-context.tsx` | `LayoutProvider`, `useLayout` |
| `studio/core/schema/episode.ts` | zod `EpisodeSpecSchema`, `SceneSchema`, `WordsSchema`, type `EpisodeSpec`, `Scene` |
| `studio/core/sequences.ts` | `planSequences`, `sliceScenes`, `sliceWords` |
| `studio/core/captions.ts` | `groupCaptionLines`, `captionLineAt`, `sampleWords` |
| `studio/core/pack.ts` | type `ComponentMeta`, `StyleComponent`, `StylePack`, `defineComponent` |
| `studio/core/packs.ts` | `PACKS`, `getPack` |
| `studio/core/validate.ts` | `validateEpisode` |
| `studio/core/episode-context.tsx` | `EpisodeContextProvider`, `useEpisodeContext` |
| `studio/core/fallback-frame.tsx` | `FallbackFrame` |
| `studio/core/scene-track.tsx` | `SceneTrack`, `SceneLayers` |
| `studio/core/compositions/*.tsx` | `ComponentPreview`, `Episode`, `Short`, `Thumbnail`, `ContactSheet`, `overlays` |
| `studio/packs/styles/flat-vector/` | `tokens.ts`, `fonts.ts`, `ui.tsx`, `components/*.tsx`, `thumbnail.tsx`, `index.ts`, `registry.json`, `assets/` |
| `studio/scripts/lib/*.ts` | `paths`, `public-dir`, `bundle`, `pixels`, `registry`, `wav`, `ffprobe`, `args` |
| `studio/scripts/*.ts` | `fetch-assets`, `build-map`, `build-registry`, `check-component`, `make-fixture`, `prepare-preview`, `render`, `bench` |

---

### Task 1: Scaffold studio, thời gian và bố cục

**Files:**
- Create: `studio/package.json`, `studio/tsconfig.json`, `studio/remotion.config.ts`, `studio/vitest.config.ts`, `studio/src/index.ts`, `studio/src/Root.tsx`, `studio/core/timing.ts`, `studio/core/layout.ts`
- Test: `studio/tests/timing.test.ts`, `studio/tests/layout.test.ts`

**Interfaces:**
- Produces: `type Word = { word: string; start: number; end: number }`; `secToFrames(sec: number, fps: number): number`; `DUCK`; `musicVolumeAt(t: number, words: Word[]): number`; `type Aspect = '16:9' | '9:16'`; `type Rect`; `type Layout = { width; height; aspect; u; safe: Rect }`; `makeLayout(width, height): Layout`; `ASPECT_SIZE: Record<Aspect, {width, height}>`.

- [ ] **Step 1: Tạo package.json và cài phụ thuộc**

`studio/package.json`:

```json
{
  "name": "video-engine-studio",
  "private": true,
  "type": "module",
  "scripts": {
    "studio": "tsx scripts/prepare-preview.ts && remotion studio src/index.ts",
    "test": "vitest run",
    "typecheck": "tsc --noEmit -p .",
    "fetch-assets": "tsx scripts/fetch-assets.ts",
    "build-map": "tsx scripts/build-map.ts",
    "build-registry": "tsx scripts/build-registry.ts",
    "check-registry": "tsx scripts/build-registry.ts --check",
    "check-component": "tsx scripts/check-component.ts",
    "check-all": "tsx scripts/check-component.ts --all",
    "make-fixture": "tsx scripts/make-fixture.ts",
    "render": "tsx scripts/render.ts",
    "bench": "tsx scripts/bench.ts"
  }
}
```

Run (trong `studio/`):

```bash
npm install --save-exact remotion @remotion/cli @remotion/renderer @remotion/bundler @remotion/layout-utils @remotion/fonts @remotion/transitions
npm install react@19 react-dom@19 zod@3 zod-to-json-schema@3
npm install -D typescript tsx vitest @types/node @types/react@19 @types/react-dom@19
npx remotion versions
```

Expected: `npx remotion versions` báo mọi gói cùng phiên bản. Nếu lệch, cài lại gói lệch với `@<phiên bản của remotion>`.

- [ ] **Step 2: Cấu hình TypeScript, Remotion, vitest**

`studio/tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "jsx": "react-jsx",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "resolveJsonModule": true,
    "noEmit": true,
    "types": ["node"],
    "lib": ["ES2022", "DOM", "DOM.Iterable"]
  },
  "include": ["src", "core", "packs", "scripts", "tests", "fixtures", "remotion.config.ts", "vitest.config.ts"]
}
```

`studio/remotion.config.ts`:

```ts
import { Config } from '@remotion/cli/config';

Config.setVideoImageFormat('jpeg');
Config.setPublicDir('./out/public');
Config.setOverwriteOutput(true);
```

`studio/vitest.config.ts`:

```ts
import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    environment: 'node',
    include: ['tests/**/*.test.ts', 'tests/**/*.test.tsx'],
  },
});
```

`studio/src/index.ts`:

```ts
import { registerRoot } from 'remotion';
import { Root } from './Root';

registerRoot(Root);
```

`studio/src/Root.tsx` (tạm thời, Task 5 thay):

```tsx
import React from 'react';

export const Root: React.FC = () => null;
```

- [ ] **Step 3: Viết test thất bại cho timing và layout**

`studio/tests/timing.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import { DUCK, musicVolumeAt, secToFrames, type Word } from '../core/timing';

describe('secToFrames', () => {
  it('rounds to the nearest frame', () => {
    expect(secToFrames(1, 30)).toBe(30);
    expect(secToFrames(0.51, 30)).toBe(15);
    expect(secToFrames(0, 30)).toBe(0);
  });
});

describe('musicVolumeAt', () => {
  const words: Word[] = [{ word: 'hello', start: 2, end: 2.5 }];

  it('ducks while a word is spoken', () => {
    expect(musicVolumeAt(2.2, words)).toBe(DUCK.low);
  });

  it('ducks inside the padding around a word', () => {
    expect(musicVolumeAt(2 - DUCK.pad + 0.01, words)).toBe(DUCK.low);
    expect(musicVolumeAt(2.5 + DUCK.pad - 0.01, words)).toBe(DUCK.low);
  });

  it('is loud far from speech', () => {
    expect(musicVolumeAt(10, words)).toBe(DUCK.high);
    expect(musicVolumeAt(0, [])).toBe(DUCK.high);
  });

  it('ramps linearly between padding and ramp distance', () => {
    const t = 2.5 + DUCK.pad + DUCK.ramp / 2;
    expect(musicVolumeAt(t, words)).toBeCloseTo((DUCK.low + DUCK.high) / 2, 5);
  });
});
```

`studio/tests/layout.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import { ASPECT_SIZE, makeLayout } from '../core/layout';

describe('makeLayout', () => {
  it('builds a 16:9 layout with 5% margins', () => {
    const l = makeLayout(1920, 1080);
    expect(l.aspect).toBe('16:9');
    expect(l.u).toBeCloseTo(10.8);
    expect(l.safe.x).toBeCloseTo(96);
    expect(l.safe.y).toBeCloseTo(54);
    expect(l.safe.w).toBeCloseTo(1728);
    expect(l.safe.h).toBeCloseTo(972);
  });

  it('builds a 9:16 layout that leaves room for the Shorts UI', () => {
    const l = makeLayout(1080, 1920);
    expect(l.aspect).toBe('9:16');
    expect(l.u).toBeCloseTo(10.8);
    expect(l.safe.x).toBeCloseTo(64.8);
    expect(l.safe.y).toBeCloseTo(230.4);
    expect(l.safe.w).toBeCloseTo(950.4);
    expect(l.safe.h).toBeCloseTo(1344);
  });

  it('exposes canonical sizes', () => {
    expect(ASPECT_SIZE['16:9']).toEqual({ width: 1920, height: 1080 });
    expect(ASPECT_SIZE['9:16']).toEqual({ width: 1080, height: 1920 });
  });
});
```

- [ ] **Step 4: Chạy test để thấy thất bại**

Run: `npx vitest run`
Expected: FAIL, không tìm thấy module `../core/timing` và `../core/layout`.

- [ ] **Step 5: Viết core/timing.ts và core/layout.ts**

`studio/core/timing.ts`:

```ts
export type Word = { word: string; start: number; end: number };

export const secToFrames = (sec: number, fps: number): number => Math.round(sec * fps);

/** Music bed levels: `low` while speech is near, `high` otherwise. Times in seconds. */
export const DUCK = { low: 0.12, high: 0.35, pad: 0.25, ramp: 0.3 } as const;

export function musicVolumeAt(t: number, words: Word[]): number {
  let distance = Infinity;
  for (const w of words) {
    const start = w.start - DUCK.pad;
    const end = w.end + DUCK.pad;
    if (t >= start && t <= end) return DUCK.low;
    distance = Math.min(distance, t < start ? start - t : t - end);
  }
  if (distance >= DUCK.ramp) return DUCK.high;
  return DUCK.low + (DUCK.high - DUCK.low) * (distance / DUCK.ramp);
}
```

`studio/core/layout.ts`:

```ts
export type Aspect = '16:9' | '9:16';
export type Rect = { x: number; y: number; w: number; h: number };
export type Layout = { width: number; height: number; aspect: Aspect; u: number; safe: Rect };

export const ASPECT_SIZE: Record<Aspect, { width: number; height: number }> = {
  '16:9': { width: 1920, height: 1080 },
  '9:16': { width: 1080, height: 1920 },
};

const MARGINS: Record<Aspect, { l: number; r: number; t: number; b: number }> = {
  '16:9': { l: 0.05, r: 0.05, t: 0.05, b: 0.05 },
  '9:16': { l: 0.06, r: 0.06, t: 0.12, b: 0.18 },
};

export function makeLayout(width: number, height: number): Layout {
  const aspect: Aspect = width >= height ? '16:9' : '9:16';
  const m = MARGINS[aspect];
  return {
    width,
    height,
    aspect,
    u: Math.min(width, height) / 100,
    safe: {
      x: width * m.l,
      y: height * m.t,
      w: width * (1 - m.l - m.r),
      h: height * (1 - m.t - m.b),
    },
  };
}
```

- [ ] **Step 6: Chạy test và typecheck**

Run: `npx vitest run && npm run typecheck`
Expected: 8 test PASS; tsc không lỗi.

- [ ] **Step 7: Commit**

```bash
cd .. && git add studio/package.json studio/package-lock.json studio/tsconfig.json studio/remotion.config.ts studio/vitest.config.ts studio/src studio/core studio/tests
git commit -m "feat(studio): scaffold Remotion project with timing and layout helpers

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Schema episode, chia chuỗi cảnh, cắt Short, dòng phụ đề

**Files:**
- Create: `studio/core/schema/episode.ts`, `studio/core/sequences.ts`, `studio/core/captions.ts`
- Test: `studio/tests/episode-schema.test.ts`, `studio/tests/sequences.test.ts`, `studio/tests/captions.test.ts`

**Interfaces:**
- Consumes: `Word`, `secToFrames` (Task 1).
- Produces:
  - `WordSchema`, `WordsSchema`, `LayerSchema`, `SceneSchema`, `ChapterSchema`, `EpisodeSpecSchema`; types `EpisodeSpec`, `Scene`, `Layer`, `Transition = 'cut' | 'fade' | 'slide'`.
  - `type PlannedScene = { scene: Scene; from: number; durationInFrames: number; transitionIn: { kind: 'fade' | 'slide'; frames: number } | null }`
  - `planSequences(scenes: Scene[], fps: number, maxTransition?: number): PlannedScene[]`
  - `sliceScenes(scenes: Scene[], start: number, end: number): Scene[]`, `sliceWords(words: Word[], start: number, end: number): Word[]`
  - `groupCaptionLines(words: Word[], maxWords?: number, maxGap?: number): Word[][]`
  - `captionLineAt(words: Word[], t: number): { words: Word[]; activeIndex: number } | null`
  - `sampleWords(text: string): Word[]`

- [ ] **Step 1: Viết test thất bại cho schema**

`studio/tests/episode-schema.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import { EpisodeSpecSchema } from '../core/schema/episode';

function makeSpec(overrides: Record<string, unknown> = {}) {
  return {
    version: 1,
    style: 'flat-vector',
    fps: 30,
    audio: { narration: 'voice/narration.wav', words: 'voice/words.json' },
    chapters: [{ title: 'Intro', start: 0 }],
    duration: 10,
    scenes: [
      { id: 's1', start: 0, end: 4, layers: [{ component: 'TitleCard', props: { title: 'Hi' } }] },
      { id: 's2', start: 4, end: 10, transition: 'fade', layers: [{ component: 'TitleCard', props: { title: 'Yo' } }] },
    ],
    ...overrides,
  };
}

const messages = (input: unknown) => {
  const r = EpisodeSpecSchema.safeParse(input);
  return r.success ? [] : r.error.issues.map((i) => i.message);
};

describe('EpisodeSpecSchema', () => {
  it('accepts a valid spec and fills defaults', () => {
    const spec = EpisodeSpecSchema.parse(makeSpec());
    expect(spec.captions).toBe(true);
    expect(spec.scenes[0].transition).toBe('cut');
  });

  it('rejects a gap between scenes', () => {
    const spec = makeSpec();
    (spec.scenes as Array<{ start: number }>)[1].start = 4.5;
    expect(messages(spec).join()).toMatch(/must start where scene 0 ends/);
  });

  it('rejects a first scene that does not start at 0', () => {
    const spec = makeSpec();
    (spec.scenes as Array<{ start: number }>)[0].start = 1;
    expect(messages(spec).join()).toMatch(/first scene must start at 0/);
  });

  it('rejects a last scene that does not end at duration', () => {
    expect(messages(makeSpec({ duration: 12 })).join()).toMatch(/last scene must end at duration/);
  });

  it('rejects scenes with no layers', () => {
    const spec = makeSpec();
    (spec.scenes as Array<{ layers: unknown[] }>)[0].layers = [];
    expect(messages(spec).length).toBeGreaterThan(0);
  });

  it('rejects duplicate scene ids', () => {
    const spec = makeSpec();
    (spec.scenes as Array<{ id: string }>)[1].id = 's1';
    expect(messages(spec).join()).toMatch(/duplicate scene id/);
  });

  it('rejects chapters out of order or not starting at 0', () => {
    expect(messages(makeSpec({ chapters: [{ title: 'A', start: 1 }] })).join()).toMatch(/first chapter must start at 0/);
    expect(
      messages(makeSpec({ chapters: [{ title: 'A', start: 0 }, { title: 'B', start: 0 }] })).join(),
    ).toMatch(/increasing order/);
  });

  it('rejects an unknown version or fps', () => {
    expect(messages(makeSpec({ version: 2 })).length).toBeGreaterThan(0);
    expect(messages(makeSpec({ fps: 60 })).length).toBeGreaterThan(0);
  });
});
```

- [ ] **Step 2: Viết test thất bại cho sequences và captions**

`studio/tests/sequences.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import type { Scene } from '../core/schema/episode';
import { planSequences, sliceScenes, sliceWords } from '../core/sequences';

const scene = (id: string, start: number, end: number, transition: Scene['transition'] = 'cut'): Scene => ({
  id,
  start,
  end,
  transition,
  layers: [{ component: 'TitleCard', props: {} }],
});

describe('planSequences', () => {
  it('keeps cut scenes at their exact frames', () => {
    const plans = planSequences([scene('a', 0, 2), scene('b', 2, 5)], 30);
    expect(plans.map((p) => [p.from, p.durationInFrames, p.transitionIn])).toEqual([
      [0, 60, null],
      [60, 90, null],
    ]);
  });

  it('extends the previous scene by the transition length so total time is unchanged', () => {
    const plans = planSequences([scene('a', 0, 2), scene('b', 2, 5, 'fade')], 30, 12);
    expect(plans[0].durationInFrames).toBe(72);
    expect(plans[1]).toMatchObject({ from: 60, durationInFrames: 90, transitionIn: { kind: 'fade', frames: 12 } });
    const total = plans.reduce((s, p) => s + p.durationInFrames - (p.transitionIn?.frames ?? 0), 0);
    expect(total).toBe(150);
  });

  it('shortens transitions for very short scenes and skips tiny ones', () => {
    const plans = planSequences([scene('a', 0, 0.4), scene('b', 0.4, 5, 'slide')], 30, 12);
    expect(plans[1].transitionIn).toEqual({ kind: 'slide', frames: 6 });
    const tiny = planSequences([scene('a', 0, 0.1), scene('b', 0.1, 5, 'fade')], 30, 12);
    expect(tiny[1].transitionIn).toBeNull();
  });
});

describe('sliceScenes', () => {
  const scenes = [scene('a', 0, 4), scene('b', 4, 8, 'fade'), scene('c', 8, 12, 'fade')];

  it('keeps overlapping scenes, clips them and shifts to zero', () => {
    const out = sliceScenes(scenes, 5, 10);
    expect(out.map((s) => [s.id, s.start, s.end, s.transition])).toEqual([
      ['b', 0, 3, 'cut'],
      ['c', 3, 5, 'fade'],
    ]);
  });

  it('rejects an empty or inverted range', () => {
    expect(() => sliceScenes(scenes, 5, 5)).toThrow(/greater than start/);
    expect(() => sliceScenes(scenes, 20, 30)).toThrow(/no scenes/);
  });
});

describe('sliceWords', () => {
  it('keeps words that overlap the range, shifted to zero', () => {
    const words = [
      { word: 'a', start: 1, end: 1.5 },
      { word: 'b', start: 4.8, end: 5.3 },
      { word: 'c', start: 6, end: 6.4 },
      { word: 'd', start: 11, end: 11.5 },
    ];
    const out = sliceWords(words, 5, 10);
    expect(out.map((w) => w.word)).toEqual(['b', 'c']);
    expect(out[0].start).toBe(0);
    expect(out[0].end).toBeCloseTo(0.3);
    expect(out[1].start).toBeCloseTo(1);
  });
});
```

`studio/tests/captions.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import { captionLineAt, groupCaptionLines, sampleWords } from '../core/captions';

const w = (word: string, start: number) => ({ word, start, end: start + 0.25 });

describe('groupCaptionLines', () => {
  it('splits by max words and by long pauses', () => {
    const words = [w('a', 0), w('b', 0.3), w('c', 0.6), w('d', 2), w('e', 2.3)];
    expect(groupCaptionLines(words, 2, 0.6).map((l) => l.map((x) => x.word).join(''))).toEqual(['ab', 'c', 'de']);
  });
});

describe('captionLineAt', () => {
  const words = [w('one', 0), w('two', 0.3), w('three', 2)];

  it('returns the line and the active word', () => {
    expect(captionLineAt(words, 0.35)).toEqual({ words: [words[0], words[1]], activeIndex: 1 });
  });

  it('keeps a line on screen briefly after its last word', () => {
    expect(captionLineAt(words, 0.8)?.activeIndex).toBe(1);
  });

  it('returns null in silence', () => {
    expect(captionLineAt(words, 1.5)).toBeNull();
    expect(captionLineAt([], 1)).toBeNull();
  });
});

describe('sampleWords', () => {
  it('spaces words 0.3s apart', () => {
    expect(sampleWords('a b')).toEqual([
      { word: 'a', start: 0, end: 0.25 },
      { word: 'b', start: 0.3, end: 0.55 },
    ]);
  });
});
```

- [ ] **Step 3: Chạy test để thấy thất bại**

Run: `npx vitest run`
Expected: FAIL, thiếu module `core/schema/episode`, `core/sequences`, `core/captions`.

- [ ] **Step 4: Viết core/schema/episode.ts**

```ts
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
```

- [ ] **Step 5: Viết core/sequences.ts và core/captions.ts**

`studio/core/sequences.ts`:

```ts
import type { Scene } from './schema/episode';
import { secToFrames, type Word } from './timing';

export type PlannedScene = {
  scene: Scene;
  from: number;
  durationInFrames: number;
  transitionIn: { kind: 'fade' | 'slide'; frames: number } | null;
};

/**
 * Converts scenes to TransitionSeries sequences. A transition overlaps two
 * sequences, so the previous sequence is extended by the transition length:
 * every scene still starts on its own frame and the total stays equal to the audio.
 */
export function planSequences(scenes: Scene[], fps: number, maxTransition = 12): PlannedScene[] {
  const bounds = scenes.map((s) => [secToFrames(s.start, fps), secToFrames(s.end, fps)] as const);
  const base = bounds.map(([a, b]) => b - a);
  base.forEach((d, i) => {
    if (d < 1) throw new Error(`scene ${scenes[i].id} is shorter than one frame`);
  });
  const plans: PlannedScene[] = scenes.map((scene, i) => ({
    scene,
    from: bounds[i][0],
    durationInFrames: base[i],
    transitionIn: null,
  }));
  for (let i = 1; i < scenes.length; i++) {
    const kind = scenes[i].transition;
    if (kind === 'cut') continue;
    const frames = Math.min(maxTransition, Math.floor(base[i - 1] / 2), Math.floor(base[i] / 2));
    if (frames < 4) continue;
    plans[i].transitionIn = { kind, frames };
    plans[i - 1].durationInFrames += frames;
  }
  return plans;
}

export function sliceScenes(scenes: Scene[], start: number, end: number): Scene[] {
  if (!(end > start)) throw new Error('range end must be greater than start');
  const EPS = 1e-6;
  const out = scenes
    .filter((s) => s.end > start + EPS && s.start < end - EPS)
    .map((s) => ({ ...s, start: Math.max(s.start, start) - start, end: Math.min(s.end, end) - start }));
  if (out.length === 0) throw new Error('range selects no scenes');
  out[0] = { ...out[0], transition: 'cut' };
  return out;
}

export function sliceWords(words: Word[], start: number, end: number): Word[] {
  return words
    .filter((w) => w.end > start && w.start < end)
    .map((w) => ({ word: w.word, start: Math.max(0, w.start - start), end: Math.min(end, w.end) - start }));
}
```

Lưu ý: test "skips tiny ones" dùng cảnh 0,1 giây (3 khung) nên `floor(3/2) = 1 < 4` → bỏ chuyển cảnh; cảnh 0,4 giây (12 khung) cho `6`.

`studio/core/captions.ts`:

```ts
import type { Word } from './timing';

const LINGER = 0.3;

export function groupCaptionLines(words: Word[], maxWords = 6, maxGap = 0.6): Word[][] {
  const lines: Word[][] = [];
  let current: Word[] = [];
  for (const w of words) {
    const prev = current[current.length - 1];
    if (current.length >= maxWords || (prev && w.start - prev.end > maxGap)) {
      lines.push(current);
      current = [];
    }
    current.push(w);
  }
  if (current.length) lines.push(current);
  return lines;
}

export function captionLineAt(words: Word[], t: number): { words: Word[]; activeIndex: number } | null {
  for (const line of groupCaptionLines(words)) {
    const first = line[0];
    const last = line[line.length - 1];
    if (t >= first.start && t <= last.end + LINGER) {
      let activeIndex = 0;
      line.forEach((w, i) => {
        if (w.start <= t) activeIndex = i;
      });
      return { words: line, activeIndex };
    }
  }
  return null;
}

export function sampleWords(text: string): Word[] {
  return text
    .split(/\s+/)
    .filter(Boolean)
    .map((word, i) => ({ word, start: Math.round(i * 0.3 * 1000) / 1000, end: Math.round((i * 0.3 + 0.25) * 1000) / 1000 }));
}
```

- [ ] **Step 6: Chạy test và typecheck**

Run: `npx vitest run && npm run typecheck`
Expected: mọi test PASS.

- [ ] **Step 7: Commit**

```bash
cd .. && git add studio/core studio/tests
git commit -m "feat(studio): episode schema, sequence planning, short slicing and caption lines

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Tài nguyên: Fluent Emoji, font Inter, bản đồ Mỹ

**Files:**
- Create: `studio/scripts/lib/paths.ts`, `studio/scripts/fluent-list.json`, `studio/scripts/fetch-assets.ts`, `studio/scripts/build-map.ts`
- Create (sinh ra, commit): `studio/packs/styles/flat-vector/assets/fluent/*.svg`, `.../fluent/manifest.json`, `.../fonts/inter-{400,700,900}.woff2`, `.../maps/us-states.json`, `.../LICENSES.md`
- Test: `studio/tests/assets.test.ts`

**Interfaces:**
- Produces: `STUDIO_ROOT: string` (`scripts/lib/paths.ts`); `toSlug(name: string): string`; `manifest.json` dạng `{ source, license, objects: [{ slug, name, file }] }`; `us-states.json` dạng `{ width: 975, height: 610, states: [{ code, name, d, cx, cy }] }` (51 phần tử: 50 bang + DC).

- [ ] **Step 1: Cài phụ thuộc**

```bash
npm install -D @fontsource/inter us-atlas d3-geo topojson-client @types/d3-geo @types/topojson-client @types/topojson-specification
```

- [ ] **Step 2: Viết test thất bại**

`studio/tests/assets.test.ts`:

```ts
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { STUDIO_ROOT } from '../scripts/lib/paths';
import list from '../scripts/fluent-list.json';
import manifest from '../packs/styles/flat-vector/assets/fluent/manifest.json';
import map from '../packs/styles/flat-vector/assets/maps/us-states.json';
import { toSlug } from '../scripts/fetch-assets';

const assets = path.join(STUDIO_ROOT, 'packs/styles/flat-vector/assets');

describe('fluent assets', () => {
  it('has at least 120 objects with SVG files', () => {
    expect(manifest.objects.length).toBeGreaterThanOrEqual(120);
    for (const o of manifest.objects) {
      const svg = fs.readFileSync(path.join(assets, 'fluent', o.file), 'utf8');
      expect(svg).toMatch(/<svg/);
    }
  });

  it('contains every required object', () => {
    const slugs = new Set(manifest.objects.map((o) => o.slug));
    for (const name of list.required) expect(slugs.has(toSlug(name))).toBe(true);
  });
});

describe('fonts', () => {
  it('ships Inter 400/700/900', () => {
    for (const w of [400, 700, 900]) expect(fs.existsSync(path.join(assets, 'fonts', `inter-${w}.woff2`))).toBe(true);
  });
});

describe('us map', () => {
  it('has 50 states plus DC with paths and centroids', () => {
    expect(map.width).toBe(975);
    expect(map.height).toBe(610);
    expect(map.states).toHaveLength(51);
    for (const s of map.states) {
      expect(s.code).toMatch(/^[A-Z]{2}$/);
      expect(s.d.startsWith('M')).toBe(true);
      expect(Number.isFinite(s.cx) && Number.isFinite(s.cy)).toBe(true);
    }
  });
});

describe('licenses', () => {
  it('documents every third-party asset', () => {
    const text = fs.readFileSync(path.join(assets, 'LICENSES.md'), 'utf8');
    expect(text).toMatch(/Fluent Emoji/);
    expect(text).toMatch(/MIT/);
    expect(text).toMatch(/Inter/);
    expect(text).toMatch(/SIL Open Font License/);
    expect(text).toMatch(/us-atlas/);
  });
});

describe('toSlug', () => {
  it('lowercases and dashes names', () => {
    expect(toSlug('Police car')).toBe('police-car');
    expect(toSlug('High-speed train')).toBe('high-speed-train');
    expect(toSlug('1st place medal')).toBe('1st-place-medal');
  });
});
```

- [ ] **Step 3: Chạy test để thấy thất bại**

Run: `npx vitest run tests/assets.test.ts`
Expected: FAIL, thiếu file.

- [ ] **Step 4: Viết paths.ts và fluent-list.json**

`studio/scripts/lib/paths.ts`:

```ts
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const STUDIO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
export const REPO_ROOT = path.resolve(STUDIO_ROOT, '..');
export const packDir = (style: string) => path.join(STUDIO_ROOT, 'packs', 'styles', style);
export const packAssetsDir = (style: string) => path.join(packDir(style), 'assets');
```

`studio/scripts/fluent-list.json` (tên thư mục trong repo `microsoft/fluentui-emoji`, so khớp không phân biệt hoa thường; `required` thiếu thì script lỗi, `extra` thiếu thì chỉ cảnh báo):

```json
{
  "required": [
    "Bus", "Automobile", "House", "School", "Airplane", "Police car", "Fire engine",
    "Money bag", "Hospital", "Locomotive", "Ambulance", "Office building"
  ],
  "extra": [
    "Taxi", "Delivery truck", "Articulated lorry", "Tractor", "Racing car", "Motorcycle", "Bicycle",
    "Kick scooter", "Railway car", "High-speed train", "Bullet train", "Light rail", "Tram", "Metro",
    "Station", "Small airplane", "Helicopter", "Rocket", "Ship", "Ferry", "Motor boat", "Sailboat",
    "Canoe", "Anchor", "Fuel pump", "Vertical traffic light", "Construction", "Stop sign",
    "Police car light", "House with garden", "Bank", "Hotel", "Factory", "Department store",
    "Convenience store", "Classical building", "Stadium", "Church", "Post office", "Castle",
    "Statue of Liberty", "Houses", "Derelict house", "Tent", "Cityscape", "Desert", "Mountain",
    "Volcano", "National park", "Beach with umbrella", "Water wave", "Tornado",
    "Cloud with lightning and rain", "Fire", "Snowflake", "Sun", "Droplet", "Globe showing Americas",
    "World map", "Dollar banknote", "Coin", "Credit card", "Chart increasing", "Chart decreasing",
    "Bar chart", "Receipt", "Scroll", "Page facing up", "Newspaper", "Books", "Envelope", "Package",
    "Shopping cart", "Hamburger", "French fries", "Pizza", "Hot dog", "Hot beverage", "Bread",
    "Red apple", "Pill", "Syringe", "Stethoscope", "Microscope", "Test tube", "DNA", "Brain",
    "Anatomical heart", "Skull", "Tooth", "Bone", "Hammer", "Wrench", "Gear", "Toolbox",
    "Light bulb", "Battery", "Electric plug", "Laptop", "Mobile phone", "Desktop computer",
    "Television", "Radio", "Camera", "Satellite antenna", "Satellite", "Locked", "Key", "Shield",
    "Police officer", "Firefighter", "Health worker", "Judge", "Student", "Teacher",
    "Factory worker", "Farmer", "Construction worker", "Detective", "Person", "Baby", "Old man",
    "Old woman", "Balance scale", "Ballot box with ballot", "Bell", "Stopwatch", "Alarm clock",
    "Hourglass done", "Calendar", "Warning", "No entry", "Prohibited", "Check mark button",
    "Cross mark", "Red question mark", "Fire extinguisher", "Bomb", "Trophy", "1st place medal",
    "Crown", "Gem stone", "Basketball", "American football", "Baseball", "Seedling",
    "Deciduous tree", "Evergreen tree", "Palm tree", "Cow", "Pig", "Chicken", "Dog face",
    "Cat face", "Horse", "Eagle", "Shark", "Mosquito", "Honeybee", "Ice", "Oil drum",
    "Briefcase", "Clipboard", "Pushpin", "Magnifying glass tilted left", "Megaphone"
  ]
}
```

- [ ] **Step 5: Viết fetch-assets.ts**

`studio/scripts/fetch-assets.ts` (tải một lần; kết quả commit):

```ts
import fs from 'node:fs';
import path from 'node:path';
import { STUDIO_ROOT, packAssetsDir } from './lib/paths';
import list from './fluent-list.json';

const REPO = 'microsoft/fluentui-emoji';
const TREE_URL = `https://api.github.com/repos/${REPO}/git/trees/main?recursive=1`;
const RAW = `https://raw.githubusercontent.com/${REPO}/main/`;

export const toSlug = (name: string) =>
  name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

const LICENSES = `# Giấy phép tài nguyên của Style Pack flat-vector

| Tài nguyên | Nguồn | Giấy phép |
|---|---|---|
| \`fluent/*.svg\` | Microsoft Fluent Emoji (bản Flat), https://github.com/microsoft/fluentui-emoji | MIT, Copyright (c) Microsoft Corporation |
| \`fonts/inter-*.woff2\` | Inter của Rasmus Andersson, qua gói npm @fontsource/inter | SIL Open Font License 1.1 |
| \`maps/us-states.json\` | us-atlas (Mike Bostock), dữ liệu U.S. Census Bureau | ISC |

Văn bản MIT của Fluent Emoji: Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files, to deal in the Software without restriction,
subject to including the copyright notice and this permission notice in all copies or substantial
portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND.
`;

type TreeEntry = { path: string; type: string };

async function findFlatSvgs(): Promise<Map<string, string>> {
  const res = await fetch(TREE_URL, { headers: { 'User-Agent': 'video-engine-studio' } });
  if (!res.ok) throw new Error(`GitHub tree request failed: ${res.status}`);
  const body = (await res.json()) as { truncated: boolean; tree: TreeEntry[] };
  if (body.truncated) throw new Error('GitHub tree response was truncated');
  const byFolder = new Map<string, string>();
  const flat = /^assets\/([^/]+)\/Flat\/[^/]+_flat\.svg$/;
  const toned = /^assets\/([^/]+)\/Default\/Flat\/[^/]+_flat_default\.svg$/;
  for (const e of body.tree) {
    const m = e.path.match(flat) ?? e.path.match(toned);
    if (m) byFolder.set(m[1].toLowerCase(), e.path);
  }
  return byFolder;
}

async function main() {
  const out = packAssetsDir('flat-vector');
  const fluentDir = path.join(out, 'fluent');
  fs.rmSync(fluentDir, { recursive: true, force: true });
  fs.mkdirSync(fluentDir, { recursive: true });

  const svgs = await findFlatSvgs();
  const objects: { slug: string; name: string; file: string }[] = [];
  const missingRequired: string[] = [];
  for (const [names, required] of [[list.required, true], [list.extra, false]] as const) {
    for (const name of names) {
      const repoPath = svgs.get(name.toLowerCase());
      if (!repoPath) {
        if (required) missingRequired.push(name);
        else console.warn(`skip (not found): ${name}`);
        continue;
      }
      const res = await fetch(RAW + encodeURI(repoPath));
      if (!res.ok) throw new Error(`download failed ${res.status}: ${repoPath}`);
      const slug = toSlug(name);
      fs.writeFileSync(path.join(fluentDir, `${slug}.svg`), await res.text());
      objects.push({ slug, name, file: `${slug}.svg` });
    }
  }
  if (missingRequired.length) throw new Error(`required objects not found: ${missingRequired.join(', ')}`);
  objects.sort((a, b) => a.slug.localeCompare(b.slug));
  fs.writeFileSync(
    path.join(fluentDir, 'manifest.json'),
    JSON.stringify({ source: REPO, license: 'MIT', objects }, null, 2) + '\n',
  );

  const fontsDir = path.join(out, 'fonts');
  fs.mkdirSync(fontsDir, { recursive: true });
  for (const w of [400, 700, 900]) {
    const src = path.join(STUDIO_ROOT, 'node_modules/@fontsource/inter/files', `inter-latin-${w}-normal.woff2`);
    fs.copyFileSync(src, path.join(fontsDir, `inter-${w}.woff2`));
  }
  fs.writeFileSync(path.join(out, 'LICENSES.md'), LICENSES);
  console.log(`fluent objects: ${objects.length}`);
}

if (process.argv[1] && path.resolve(process.argv[1]).endsWith(path.join('scripts', 'fetch-assets.ts'))) {
  main().catch((e) => {
    console.error(e);
    process.exit(1);
  });
}
```

- [ ] **Step 6: Viết build-map.ts**

`studio/scripts/build-map.ts`:

```ts
import fs from 'node:fs';
import path from 'node:path';
import { geoPath } from 'd3-geo';
import { feature } from 'topojson-client';
import type { GeometryCollection, Topology } from 'topojson-specification';
import { STUDIO_ROOT, packAssetsDir } from './lib/paths';

const FIPS: Record<string, string> = {
  '01': 'AL', '02': 'AK', '04': 'AZ', '05': 'AR', '06': 'CA', '08': 'CO', '09': 'CT', '10': 'DE',
  '11': 'DC', '12': 'FL', '13': 'GA', '15': 'HI', '16': 'ID', '17': 'IL', '18': 'IN', '19': 'IA',
  '20': 'KS', '21': 'KY', '22': 'LA', '23': 'ME', '24': 'MD', '25': 'MA', '26': 'MI', '27': 'MN',
  '28': 'MS', '29': 'MO', '30': 'MT', '31': 'NE', '32': 'NV', '33': 'NH', '34': 'NJ', '35': 'NM',
  '36': 'NY', '37': 'NC', '38': 'ND', '39': 'OH', '40': 'OK', '41': 'OR', '42': 'PA', '44': 'RI',
  '45': 'SC', '46': 'SD', '47': 'TN', '48': 'TX', '49': 'UT', '50': 'VT', '51': 'VA', '53': 'WA',
  '54': 'WV', '55': 'WI', '56': 'WY',
};

const file = path.join(STUDIO_ROOT, 'node_modules/us-atlas/states-albers-10m.json');
const topo = JSON.parse(fs.readFileSync(file, 'utf8')) as Topology<{ states: GeometryCollection<{ name: string }> }>;
const collection = feature(topo, topo.objects.states);
const pathGen = geoPath().digits(1);

const states = collection.features
  .filter((f) => FIPS[String(f.id)])
  .map((f) => {
    const [cx, cy] = pathGen.centroid(f);
    return {
      code: FIPS[String(f.id)],
      name: f.properties.name,
      d: pathGen(f) ?? '',
      cx: Math.round(cx * 10) / 10,
      cy: Math.round(cy * 10) / 10,
    };
  })
  .sort((a, b) => a.code.localeCompare(b.code));

if (states.length !== 51) throw new Error(`expected 51 states, got ${states.length}`);
const outDir = path.join(packAssetsDir('flat-vector'), 'maps');
fs.mkdirSync(outDir, { recursive: true });
fs.writeFileSync(path.join(outDir, 'us-states.json'), JSON.stringify({ width: 975, height: 610, states }) + '\n');
console.log(`wrote ${states.length} states`);
```

- [ ] **Step 7: Chạy hai script rồi chạy test**

```bash
npm run fetch-assets && npm run build-map && npx vitest run && npm run typecheck
```

Expected: `fluent objects: N` với N ≥ 120 (nếu < 120 thì bổ sung tên trong `extra` bằng tên thư mục thật của repo, chạy lại); `wrote 51 states`; mọi test PASS. Ghi lại các tên `extra` bị bỏ qua trong báo cáo.

- [ ] **Step 8: Commit**

```bash
cd .. && git add studio/package.json studio/package-lock.json studio/scripts studio/packs/styles/flat-vector/assets studio/tests/assets.test.ts
git commit -m "feat(studio): fetch Fluent Emoji objects, Inter fonts and US state map

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Khung Style Pack, kiểm tra episode, registry và 3 component đầu

**Files:**
- Create: `studio/core/pack.ts`, `studio/core/packs.ts`, `studio/core/validate.ts`, `studio/core/layout-context.tsx`
- Create: `studio/packs/styles/flat-vector/tokens.ts`, `fonts.ts`, `ui.tsx`, `index.ts`, `components/TitleCard.tsx`, `components/ChapterCard.tsx`, `components/StatNumber.tsx`
- Create: `studio/scripts/lib/registry.ts`, `studio/scripts/build-registry.ts`
- Modify (sinh ra): `studio/packs/styles/flat-vector/registry.json`; Create (sinh ra): `studio/schema/episode.schema.json`
- Test: `studio/tests/validate.test.ts`, `studio/tests/registry.test.ts`

**Interfaces:**
- Consumes: `Aspect`, `makeLayout` (Task 1); `EpisodeSpec`, `EpisodeSpecSchema` (Task 2); `STUDIO_ROOT`, `packDir` (Task 3).
- Produces:
  - `type ComponentMeta = { name: string; description: string; aspects: Aspect[]; fullBleed?: boolean; previewSeconds?: number; exampleProps: Record<string, unknown> }`
  - `type StyleComponent = { meta: ComponentMeta; schema: z.ZodTypeAny; Component: React.FC<any> }`
  - `type PackTokens = { colors: { background: string }; motion: { transitionFrames: number } }`
  - `type StylePack = { name: string; tokens: PackTokens; components: Record<string, StyleComponent> }`
  - `defineComponent(c): StyleComponent`; `PACKS`, `getPack(name): StylePack`; `validateEpisode(spec, pack): string[]`
  - `LayoutProvider({ width, height, children })`, `useLayout(): Layout`
  - Pack helpers (`ui.tsx`): `OBJECT_SLUGS`, `objectSchema`, `hexColor`, `useEnter(delay?, durationInFrames?)`, `SafeArea`, `FitText`, `FluentObject`; `tokens`; `loadPackFonts()`
  - `flatVector: StylePack` (default export của `packs/styles/flat-vector/index.ts`), `components` mảng sẽ được Task 6, 7 nối thêm.
  - `buildRegistry(pack)`, `buildEpisodeSchema()`, `toJsonSchema(schema)`

- [ ] **Step 1: Viết test thất bại**

`studio/tests/validate.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import { z } from 'zod';
import type { StylePack } from '../core/pack';
import { EpisodeSpecSchema } from '../core/schema/episode';
import { validateEpisode } from '../core/validate';

const pack: StylePack = {
  name: 'fake',
  tokens: { colors: { background: '#ffffff' }, motion: { transitionFrames: 12 } },
  components: {
    Box: {
      meta: { name: 'Box', description: 'A box', aspects: ['16:9'], exampleProps: { size: 1 } },
      schema: z.object({ size: z.number().min(1) }),
      Component: () => null,
    },
  },
};

const spec = (layers: unknown[], style = 'fake') =>
  EpisodeSpecSchema.parse({
    version: 1,
    style,
    fps: 30,
    audio: { narration: 'n.wav', words: 'w.json' },
    duration: 2,
    scenes: [{ id: 's1', start: 0, end: 2, layers }],
  });

describe('validateEpisode', () => {
  it('accepts known components with valid props', () => {
    expect(validateEpisode(spec([{ component: 'Box', props: { size: 2 } }]), pack)).toEqual([]);
  });

  it('reports unknown components', () => {
    expect(validateEpisode(spec([{ component: 'Nope', props: {} }]), pack)).toEqual([
      'scene s1 layer 0: unknown component "Nope"',
    ]);
  });

  it('reports invalid props with their path', () => {
    const errors = validateEpisode(spec([{ component: 'Box', props: { size: 0 } }]), pack);
    expect(errors).toHaveLength(1);
    expect(errors[0]).toMatch(/^scene s1 layer 0 \(Box\): size: /);
  });

  it('reports a style mismatch', () => {
    expect(validateEpisode(spec([{ component: 'Box', props: { size: 2 } }], 'other'), pack)).toEqual([
      'episode style "other" does not match pack "fake"',
    ]);
  });
});
```

`studio/tests/registry.test.ts`:

```ts
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import flatVector from '../packs/styles/flat-vector';
import { buildEpisodeSchema, buildRegistry } from '../scripts/lib/registry';
import { STUDIO_ROOT } from '../scripts/lib/paths';

const readJson = (p: string) => JSON.parse(fs.readFileSync(path.join(STUDIO_ROOT, p), 'utf8'));

describe('flat-vector pack', () => {
  it('keys components by their meta name', () => {
    for (const [key, c] of Object.entries(flatVector.components)) expect(c.meta.name).toBe(key);
  });

  it('has example props that satisfy each schema', () => {
    for (const c of Object.values(flatVector.components)) {
      const r = c.schema.safeParse(c.meta.exampleProps);
      expect(r.success, `${c.meta.name}: ${r.success ? '' : r.error.message}`).toBe(true);
    }
  });
});

describe('buildRegistry', () => {
  it('emits only the keys the backend accepts, sorted by name', () => {
    const reg = buildRegistry(flatVector);
    expect(Object.keys(reg)).toEqual(['components']);
    const names = reg.components.map((c) => c.name);
    expect(names).toEqual([...names].sort());
    for (const c of reg.components) {
      expect(Object.keys(c).sort()).toEqual(['aspects', 'description', 'exampleProps', 'name', 'propsSchema']);
      expect(c.propsSchema.type).toBe('object');
      expect(c.propsSchema).not.toHaveProperty('$schema');
    }
  });

  it('matches the committed registry.json and episode.schema.json', () => {
    expect(readJson('packs/styles/flat-vector/registry.json')).toEqual(buildRegistry(flatVector));
    expect(readJson('schema/episode.schema.json')).toEqual(buildEpisodeSchema());
  });
});
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `npx vitest run tests/validate.test.ts tests/registry.test.ts`
Expected: FAIL, thiếu module.

- [ ] **Step 3: Viết core/pack.ts, core/layout-context.tsx, core/validate.ts**

`studio/core/pack.ts`:

```ts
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

export type StylePack = {
  name: string;
  tokens: PackTokens;
  components: Record<string, StyleComponent>;
};

export function defineComponent<S extends z.ZodTypeAny>(c: {
  meta: ComponentMeta;
  schema: S;
  Component: React.FC<z.infer<S>>;
}): StyleComponent {
  return c as StyleComponent;
}
```

`studio/core/layout-context.tsx`:

```tsx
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
```

`studio/core/validate.ts`:

```ts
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
```

Lưu ý: test "reports a style mismatch" chỉ có lỗi style vì props hợp lệ.

- [ ] **Step 4: Viết tokens, fonts, ui của pack**

`studio/packs/styles/flat-vector/tokens.ts`:

```ts
export const tokens = {
  colors: {
    background: '#F4EEE2',
    ink: '#1E1E24',
    muted: '#6B6A70',
    accent: '#E4572E',
    accent2: '#2E86AB',
    highlight: '#FFD166',
    sky: '#BFE3F2',
    grass: '#9BC53D',
    road: '#4A4A52',
    water: '#5FA8D3',
    white: '#FFFFFF',
    landBase: '#D8D0C2',
  },
  font: { family: 'Inter' },
  motion: { transitionFrames: 12, enterFrames: 18 },
} as const;
```

`studio/packs/styles/flat-vector/fonts.ts`:

```ts
import { loadFont } from '@remotion/fonts';
import { staticFile } from 'remotion';
import { tokens } from './tokens';

let started = false;

/** Call once from Root (browser only): Node scripts must not load fonts. */
export function loadPackFonts(): void {
  if (started) return;
  started = true;
  for (const weight of ['400', '700', '900'] as const) {
    void loadFont({ family: tokens.font.family, url: staticFile(`pack/fonts/inter-${weight}.woff2`), weight });
  }
}
```

`studio/packs/styles/flat-vector/ui.tsx`:

```tsx
import React from 'react';
import { z } from 'zod';
import { Img, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { fitText } from '@remotion/layout-utils';
import { useLayout } from '../../../core/layout-context';
import manifest from './assets/fluent/manifest.json';
import { tokens } from './tokens';

export const OBJECT_SLUGS = manifest.objects.map((o) => o.slug) as [string, ...string[]];
export const objectSchema = z.enum(OBJECT_SLUGS);
export const hexColor = z.string().regex(/^#[0-9a-fA-F]{6}$/);

/** 0 → 1 spring that starts after `delay` frames. */
export function useEnter(delay = 0, durationInFrames: number = tokens.motion.enterFrames): number {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - delay, fps, config: { damping: 200 }, durationInFrames });
}

export const SafeArea: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => {
  const { safe } = useLayout();
  return (
    <div
      style={{
        position: 'absolute',
        left: safe.x,
        top: safe.y,
        width: safe.w,
        height: safe.h,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/** Single-line text that shrinks to fit `maxWidth`. `measure` sizes by another string (e.g. a final counter value). */
export const FitText: React.FC<{
  text: string;
  maxWidth: number;
  maxSize: number;
  weight?: 400 | 700 | 900;
  color?: string;
  measure?: string;
  style?: React.CSSProperties;
}> = ({ text, maxWidth, maxSize, weight = 700, color = tokens.colors.ink, measure, style }) => {
  const { fontSize } = fitText({
    text: measure ?? text,
    withinWidth: maxWidth,
    fontFamily: tokens.font.family,
    fontWeight: weight,
  });
  return (
    <div
      style={{
        fontFamily: tokens.font.family,
        fontWeight: weight,
        fontSize: Math.min(maxSize, fontSize),
        color,
        whiteSpace: 'nowrap',
        lineHeight: 1.1,
        textAlign: 'center',
        ...style,
      }}
    >
      {text}
    </div>
  );
};

export const FluentObject: React.FC<{ slug: string; size: number; style?: React.CSSProperties }> = ({
  slug,
  size,
  style,
}) => (
  <Img
    src={staticFile(`pack/fluent/${slug}.svg`)}
    style={{ width: size, height: size, objectFit: 'contain', ...style }}
  />
);
```

- [ ] **Step 5: Viết TitleCard, ChapterCard, StatNumber**

`studio/packs/styles/flat-vector/components/TitleCard.tsx`:

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, SafeArea, useEnter } from '../ui';

const schema = z.object({
  title: z.string().min(1).max(80),
  subtitle: z.string().max(120).optional(),
});
type Props = z.infer<typeof schema>;

const TitleCard: React.FC<Props> = ({ title, subtitle }) => {
  const { safe, u } = useLayout();
  const t = useEnter();
  const s = useEnter(8);
  return (
    <AbsoluteFill>
      <SafeArea style={{ gap: 2 * u }}>
        <div style={{ opacity: t, transform: `translateY(${(1 - t) * 4 * u}px)` }}>
          <FitText text={title} maxWidth={safe.w * 0.9} maxSize={14 * u} weight={900} />
        </div>
        {subtitle ? (
          <div
            style={{
              opacity: s,
              fontFamily: tokens.font.family,
              fontWeight: 400,
              fontSize: 4 * u,
              color: tokens.colors.muted,
              textAlign: 'center',
              maxWidth: safe.w * 0.8,
            }}
          >
            {subtitle}
          </div>
        ) : null}
        <div style={{ width: 20 * u * t, height: 0.8 * u, background: tokens.colors.accent, borderRadius: u }} />
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: TitleCard,
  meta: {
    name: 'TitleCard',
    description: 'Big centered title with an optional subtitle. Use for the opening line and for big statements.',
    aspects: ['16:9', '9:16'],
    exampleProps: { title: 'Every Rule Explained', subtitle: 'Why the rules exist in the first place' },
  },
});
```

`studio/packs/styles/flat-vector/components/ChapterCard.tsx`:

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, SafeArea, useEnter } from '../ui';

const schema = z.object({
  number: z.number().int().min(1).max(99),
  title: z.string().min(1).max(60),
  variant: z.enum(['full', 'banner']).default('full'),
});
type Props = z.infer<typeof schema>;

const ChapterCard: React.FC<Props> = ({ number, title, variant }) => {
  const { safe, u } = useLayout();
  const t = useEnter();
  if (variant === 'banner') {
    return (
      <AbsoluteFill>
        <div
          style={{
            position: 'absolute',
            left: safe.x,
            top: safe.y,
            transform: `translateX(${(t - 1) * 40 * u}px)`,
            background: tokens.colors.ink,
            color: tokens.colors.white,
            fontFamily: tokens.font.family,
            borderRadius: u,
            padding: `${1.2 * u}px ${2.4 * u}px`,
            display: 'flex',
            gap: 1.6 * u,
            alignItems: 'baseline',
            maxWidth: safe.w * 0.8,
          }}
        >
          <span style={{ fontWeight: 900, fontSize: 3 * u, color: tokens.colors.highlight }}>{number}</span>
          <span style={{ fontWeight: 700, fontSize: 3 * u, whiteSpace: 'nowrap' }}>{title}</span>
        </div>
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill>
      <SafeArea style={{ gap: 2 * u }}>
        <div
          style={{
            opacity: t,
            fontFamily: tokens.font.family,
            fontWeight: 900,
            fontSize: 3.5 * u,
            letterSpacing: 0.6 * u,
            color: tokens.colors.accent,
          }}
        >
          CHAPTER {number}
        </div>
        <div style={{ opacity: t, transform: `scale(${0.9 + 0.1 * t})` }}>
          <FitText text={title} maxWidth={safe.w * 0.9} maxSize={11 * u} weight={900} />
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: ChapterCard,
  meta: {
    name: 'ChapterCard',
    description: 'Chapter title. "full" fills the screen between chapters; "banner" is a small tag in the top-left corner.',
    aspects: ['16:9', '9:16'],
    exampleProps: { number: 2, title: 'The Rules', variant: 'full' },
  },
});
```

`studio/packs/styles/flat-vector/components/StatNumber.tsx`:

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, SafeArea, useEnter } from '../ui';

const schema = z.object({
  value: z.number().finite(),
  prefix: z.string().max(4).default(''),
  suffix: z.string().max(12).default(''),
  decimals: z.number().int().min(0).max(2).default(0),
  caption: z.string().min(1).max(90),
});
type Props = z.infer<typeof schema>;

const format = (n: number, decimals: number) =>
  n.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });

const StatNumber: React.FC<Props> = ({ value, prefix, suffix, decimals, caption }) => {
  const { safe, u } = useLayout();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = interpolate(frame, [0, 1.2 * fps], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const c = useEnter(10);
  const finalText = `${prefix}${format(value, decimals)}${suffix}`;
  return (
    <AbsoluteFill>
      <SafeArea style={{ gap: 2 * u }}>
        <FitText
          text={`${prefix}${format(value * p, decimals)}${suffix}`}
          measure={finalText}
          maxWidth={safe.w * 0.9}
          maxSize={20 * u}
          weight={900}
          color={tokens.colors.accent}
        />
        <div
          style={{
            opacity: c,
            fontFamily: tokens.font.family,
            fontWeight: 700,
            fontSize: 4 * u,
            color: tokens.colors.ink,
            textAlign: 'center',
            maxWidth: safe.w * 0.8,
          }}
        >
          {caption}
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: StatNumber,
  meta: {
    name: 'StatNumber',
    description: 'One big number that counts up, with a short caption. Use for a single striking statistic.',
    aspects: ['16:9', '9:16'],
    exampleProps: { value: 480000, suffix: ' buses', caption: 'School buses on US roads every school day' },
  },
});
```

- [ ] **Step 6: Viết index của pack và core/packs.ts**

`studio/packs/styles/flat-vector/index.ts`:

```ts
import type { StyleComponent, StylePack } from '../../../core/pack';
import ChapterCard from './components/ChapterCard';
import StatNumber from './components/StatNumber';
import TitleCard from './components/TitleCard';
import { tokens } from './tokens';

const components: StyleComponent[] = [TitleCard, ChapterCard, StatNumber];

export const flatVector: StylePack = {
  name: 'flat-vector',
  tokens,
  components: Object.fromEntries(components.map((c) => [c.meta.name, c])),
};

export default flatVector;
```

`studio/core/packs.ts`:

```ts
import flatVector from '../packs/styles/flat-vector';
import type { StylePack } from './pack';

export const PACKS: Record<string, StylePack> = { [flatVector.name]: flatVector };

export function getPack(name: string): StylePack {
  const pack = PACKS[name];
  if (!pack) throw new Error(`Unknown style pack: ${name}`);
  return pack;
}
```

- [ ] **Step 7: Viết lib registry và build-registry**

`studio/scripts/lib/registry.ts`:

```ts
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
```

`studio/scripts/build-registry.ts`:

```ts
import fs from 'node:fs';
import path from 'node:path';
import { PACKS } from '../core/packs';
import { buildEpisodeSchema, buildRegistry } from './lib/registry';
import { STUDIO_ROOT, packDir } from './lib/paths';

const check = process.argv.includes('--check');
const files: [string, unknown][] = [
  ...Object.values(PACKS).map((p) => [path.join(packDir(p.name), 'registry.json'), buildRegistry(p)] as [string, unknown]),
  [path.join(STUDIO_ROOT, 'schema', 'episode.schema.json'), buildEpisodeSchema()],
];

let stale = 0;
for (const [file, data] of files) {
  const text = JSON.stringify(data, null, 2) + '\n';
  if (check) {
    const current = fs.existsSync(file) ? fs.readFileSync(file, 'utf8') : '';
    if (current !== text) {
      console.error(`out of date: ${path.relative(STUDIO_ROOT, file)} (run npm run build-registry)`);
      stale++;
    }
  } else {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, text);
    console.log(`wrote ${path.relative(STUDIO_ROOT, file)}`);
  }
}
if (stale) process.exit(1);
```

- [ ] **Step 8: Sinh registry, chạy test, kiểm tra backend vẫn đọc được**

```bash
npm run build-registry && npx vitest run && npm run typecheck && npm run check-registry
cd ../backend && .venv/Scripts/python -m engine validate && .venv/Scripts/python -m pytest -q
```

Expected: test studio PASS; `check-registry` thoát 0; backend in `OK: 1 channel(s), 2 format(s), 1 style(s)` và 96 test PASS. Nếu `python -m engine` không chạy, dùng `.venv/Scripts/engine validate`.

- [ ] **Step 9: Commit**

```bash
cd .. && git add studio/core studio/packs studio/scripts studio/schema studio/tests
git commit -m "feat(studio): style pack framework, episode validation, registry and first components

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: ComponentPreview và check-component

**Files:**
- Create: `studio/core/compositions/ComponentPreview.tsx`, `studio/scripts/lib/public-dir.ts`, `studio/scripts/lib/bundle.ts`, `studio/scripts/lib/pixels.ts`, `studio/scripts/check-component.ts`
- Modify: `studio/src/Root.tsx`, `.gitignore`
- Create (sinh ra): `studio/snapshots/<Component>/*.png`
- Test: `studio/tests/pixels.test.ts`, `studio/tests/public-dir.test.ts`

**Interfaces:**
- Consumes: `getPack`, `StylePack` (Task 4); `ASPECT_SIZE`, `Aspect` (Task 1); `STUDIO_ROOT`, `packAssetsDir` (Task 3); `loadPackFonts` (Task 4).
- Produces:
  - `type PreviewProps = { style: string; component: string; props: Record<string, unknown>; aspect: Aspect }`; `ComponentPreview`; `previewMetadata`
  - `preparePublicDir(opts: { style: string; episodeDir?: string; episodeFiles?: string[]; outDir?: string }): string`
  - `bundleStudio(publicDir: string): Promise<string>` (trả về serveUrl)
  - `analyzePng(buf: Buffer, background: string): { lumaStd: number; edgeRatio: number }`, `diffRatio(a: Buffer, b: Buffer): number`, `LIMITS = { blankStd: 4, edgeRatio: 0.002, diff: 0.005 }`
  - `checkComponents(names: string[], opts: { update: boolean; style?: string }): Promise<string[]>` (danh sách lỗi)

- [ ] **Step 1: Cài phụ thuộc**

```bash
npm install -D pngjs pixelmatch@6 @types/pngjs @types/pixelmatch
```

- [ ] **Step 2: Viết test thất bại**

`studio/tests/pixels.test.ts`:

```ts
import { PNG } from 'pngjs';
import { describe, expect, it } from 'vitest';
import { analyzePng, diffRatio } from '../scripts/lib/pixels';

const BG = '#F4EEE2';

function png(width: number, height: number, paint?: (x: number, y: number) => boolean): Buffer {
  const img = new PNG({ width, height });
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4;
      const on = paint?.(x, y) ?? false;
      img.data[i] = on ? 20 : 0xf4;
      img.data[i + 1] = on ? 20 : 0xee;
      img.data[i + 2] = on ? 20 : 0xe2;
      img.data[i + 3] = 255;
    }
  }
  return PNG.sync.write(img);
}

describe('analyzePng', () => {
  it('flags a blank frame', () => {
    const s = analyzePng(png(200, 100), BG);
    expect(s.lumaStd).toBeLessThan(1);
    expect(s.edgeRatio).toBe(0);
  });

  it('accepts content in the middle', () => {
    const s = analyzePng(png(200, 100, (x, y) => x > 60 && x < 140 && y > 30 && y < 70), BG);
    expect(s.lumaStd).toBeGreaterThan(4);
    expect(s.edgeRatio).toBe(0);
  });

  it('detects content touching the edge', () => {
    const s = analyzePng(png(200, 100, (x) => x < 10), BG);
    expect(s.edgeRatio).toBeGreaterThan(0.002);
  });
});

describe('diffRatio', () => {
  it('is 0 for identical images and positive otherwise', () => {
    const a = png(50, 50);
    expect(diffRatio(a, a)).toBe(0);
    expect(diffRatio(a, png(50, 50, (x) => x < 25))).toBeGreaterThan(0.4);
    expect(diffRatio(a, png(60, 50))).toBe(1);
  });
});
```

`studio/tests/public-dir.test.ts`:

```ts
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { preparePublicDir } from '../scripts/lib/public-dir';

const made: string[] = [];
afterEach(() => made.splice(0).forEach((d) => fs.rmSync(d, { recursive: true, force: true })));

describe('preparePublicDir', () => {
  it('copies pack assets and the listed episode media', () => {
    const ep = fs.mkdtempSync(path.join(os.tmpdir(), 'ep-'));
    made.push(ep);
    fs.mkdirSync(path.join(ep, 'voice'));
    fs.writeFileSync(path.join(ep, 'voice', 'narration.wav'), 'x');
    const out = preparePublicDir({ style: 'flat-vector', episodeDir: ep, episodeFiles: ['voice/narration.wav'] });
    made.push(out);
    expect(fs.existsSync(path.join(out, 'pack', 'fluent', 'manifest.json'))).toBe(true);
    expect(fs.readFileSync(path.join(out, 'episode', 'voice', 'narration.wav'), 'utf8')).toBe('x');
  });

  it('refuses paths that escape the episode folder', () => {
    expect(() => preparePublicDir({ style: 'flat-vector', episodeDir: os.tmpdir(), episodeFiles: ['../x.wav'] })).toThrow(
      /inside the episode/,
    );
  });

  it('reports missing media', () => {
    expect(() =>
      preparePublicDir({ style: 'flat-vector', episodeDir: os.tmpdir(), episodeFiles: ['nope/missing.wav'] }),
    ).toThrow(/Missing episode media/);
  });
});
```

- [ ] **Step 3: Chạy test để thấy thất bại**

Run: `npx vitest run tests/pixels.test.ts tests/public-dir.test.ts`
Expected: FAIL, thiếu module.

- [ ] **Step 4: Viết pixels.ts và public-dir.ts**

`studio/scripts/lib/pixels.ts`:

```ts
import pixelmatch from 'pixelmatch';
import { PNG } from 'pngjs';

export const LIMITS = { blankStd: 4, edgeRatio: 0.002, diff: 0.005 } as const;

const hexToRgb = (hex: string): [number, number, number] => {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};

export function analyzePng(buf: Buffer, background: string, bandFraction = 0.015, tolerance = 24) {
  const img = PNG.sync.read(buf);
  const { width, height, data } = img;
  const [br, bg, bb] = hexToRgb(background);
  const band = Math.max(1, Math.round(bandFraction * Math.min(width, height)));
  let sum = 0;
  let sumSq = 0;
  let edgeTotal = 0;
  let edgeContent = 0;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4;
      const r = data[i];
      const g = data[i + 1];
      const b = data[i + 2];
      const luma = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      sum += luma;
      sumSq += luma * luma;
      if (x < band || y < band || x >= width - band || y >= height - band) {
        edgeTotal++;
        if (Math.max(Math.abs(r - br), Math.abs(g - bg), Math.abs(b - bb)) > tolerance) edgeContent++;
      }
    }
  }
  const n = width * height;
  const mean = sum / n;
  return { lumaStd: Math.sqrt(Math.max(0, sumSq / n - mean * mean)), edgeRatio: edgeTotal ? edgeContent / edgeTotal : 0 };
}

export function diffRatio(a: Buffer, b: Buffer): number {
  const A = PNG.sync.read(a);
  const B = PNG.sync.read(b);
  if (A.width !== B.width || A.height !== B.height) return 1;
  const changed = pixelmatch(A.data, B.data, undefined, A.width, A.height, { threshold: 0.1 });
  return changed / (A.width * A.height);
}
```

`studio/scripts/lib/public-dir.ts`:

```ts
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { packAssetsDir } from './paths';

/**
 * Builds the folder Remotion serves as staticFile(): pack assets under `pack/`,
 * episode media under `episode/<relative path>`.
 */
export function preparePublicDir(opts: {
  style: string;
  episodeDir?: string;
  episodeFiles?: string[];
  outDir?: string;
}): string {
  for (const rel of opts.episodeFiles ?? []) {
    if (path.isAbsolute(rel) || rel.split(/[\\/]/).includes('..')) {
      throw new Error(`Episode media path must be relative and inside the episode: ${rel}`);
    }
    if (!opts.episodeDir || !fs.existsSync(path.join(opts.episodeDir, rel))) {
      throw new Error(`Missing episode media: ${path.join(opts.episodeDir ?? '', rel)}`);
    }
  }
  const out = opts.outDir ?? fs.mkdtempSync(path.join(os.tmpdir(), 'studio-public-'));
  fs.rmSync(out, { recursive: true, force: true });
  fs.mkdirSync(out, { recursive: true });
  fs.cpSync(packAssetsDir(opts.style), path.join(out, 'pack'), { recursive: true });
  for (const rel of opts.episodeFiles ?? []) {
    const dst = path.join(out, 'episode', rel);
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    fs.copyFileSync(path.join(opts.episodeDir!, rel), dst);
  }
  return out;
}
```

- [ ] **Step 5: Chạy test pixels và public-dir**

Run: `npx vitest run tests/pixels.test.ts tests/public-dir.test.ts`
Expected: PASS.

- [ ] **Step 6: Viết ComponentPreview, cập nhật Root, viết bundle.ts**

`studio/core/compositions/ComponentPreview.tsx`:

```tsx
import React, { useMemo } from 'react';
import { AbsoluteFill, type CalculateMetadataFunction } from 'remotion';
import { ASPECT_SIZE, type Aspect } from '../layout';
import { getPack } from '../packs';

export type PreviewProps = { style: string; component: string; props: Record<string, unknown>; aspect: Aspect };

export const ComponentPreview: React.FC<PreviewProps> = ({ style, component, props }) => {
  const pack = getPack(style);
  const c = pack.components[component];
  if (!c) throw new Error(`Unknown component: ${component}`);
  const parsed = useMemo(() => c.schema.parse(props), [c, props]);
  return (
    <AbsoluteFill style={{ backgroundColor: pack.tokens.colors.background }}>
      <c.Component {...parsed} />
    </AbsoluteFill>
  );
};

export const previewMetadata: CalculateMetadataFunction<PreviewProps> = ({ props }) => {
  const c = getPack(props.style).components[props.component];
  return { ...ASPECT_SIZE[props.aspect], fps: 30, durationInFrames: Math.round((c?.meta.previewSeconds ?? 5) * 30) };
};
```

`studio/src/Root.tsx`:

```tsx
import React from 'react';
import { Composition } from 'remotion';
import { ComponentPreview, previewMetadata, type PreviewProps } from '../core/compositions/ComponentPreview';
import { loadPackFonts } from '../packs/styles/flat-vector/fonts';

loadPackFonts();

const previewDefaults: PreviewProps = {
  style: 'flat-vector',
  component: 'TitleCard',
  props: { title: 'Every Rule Explained' },
  aspect: '16:9',
};

export const Root: React.FC = () => (
  <>
    <Composition
      id="ComponentPreview"
      component={ComponentPreview}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={150}
      defaultProps={previewDefaults}
      calculateMetadata={previewMetadata}
    />
  </>
);
```

`studio/scripts/lib/bundle.ts`:

```ts
import path from 'node:path';
import { bundle } from '@remotion/bundler';
import { STUDIO_ROOT } from './paths';

export async function bundleStudio(publicDir: string): Promise<string> {
  return bundle({ entryPoint: path.join(STUDIO_ROOT, 'src', 'index.ts'), publicDir, onProgress: () => undefined });
}
```

- [ ] **Step 7: Viết check-component.ts**

`studio/scripts/check-component.ts`:

```ts
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { renderStill, selectComposition } from '@remotion/renderer';
import { getPack } from '../core/packs';
import type { Aspect } from '../core/layout';
import { bundleStudio } from './lib/bundle';
import { STUDIO_ROOT } from './lib/paths';
import { LIMITS, analyzePng, diffRatio } from './lib/pixels';
import { preparePublicDir } from './lib/public-dir';

const FRACTIONS = [0.1, 0.5, 0.9];
const aspectTag = (a: Aspect) => a.replace(':', 'x');

export async function checkComponents(names: string[], opts: { update: boolean; style?: string }): Promise<string[]> {
  const style = opts.style ?? 'flat-vector';
  const pack = getPack(style);
  const errors: string[] = [];

  const tsc = spawnSync('npx', ['tsc', '--noEmit', '-p', '.'], { cwd: STUDIO_ROOT, stdio: 'inherit', shell: true });
  if (tsc.status !== 0) return ['tsc failed'];

  for (const name of names) {
    const c = pack.components[name];
    if (!c) {
      errors.push(`${name}: unknown component`);
      continue;
    }
    const r = c.schema.safeParse(c.meta.exampleProps);
    if (!r.success) errors.push(`${name}: exampleProps invalid: ${r.error.message}`);
  }
  if (errors.length) return errors;

  const publicDir = preparePublicDir({ style });
  try {
    const serveUrl = await bundleStudio(publicDir);
    for (const name of names) {
      const c = pack.components[name];
      for (const aspect of c.meta.aspects) {
        const inputProps = { style, component: name, props: c.meta.exampleProps, aspect };
        const composition = await selectComposition({ serveUrl, id: 'ComponentPreview', inputProps });
        for (const frac of FRACTIONS) {
          const frame = Math.min(composition.durationInFrames - 1, Math.round(frac * composition.durationInFrames));
          const file = `${aspectTag(aspect)}-${Math.round(frac * 100)}.png`;
          const output = path.join(STUDIO_ROOT, 'out', 'check', name, file);
          fs.mkdirSync(path.dirname(output), { recursive: true });
          await renderStill({ composition, serveUrl, output, inputProps, frame, imageFormat: 'png', scale: 0.5 });
          const buf = fs.readFileSync(output);
          const where = `${name} ${aspect} @${Math.round(frac * 100)}%`;
          const stats = analyzePng(buf, pack.tokens.colors.background);
          if (stats.lumaStd < LIMITS.blankStd) errors.push(`${where}: frame looks blank (std ${stats.lumaStd.toFixed(2)})`);
          if (!c.meta.fullBleed && stats.edgeRatio > LIMITS.edgeRatio) {
            errors.push(`${where}: content touches the frame edge (${(stats.edgeRatio * 100).toFixed(2)}%)`);
          }
          const snap = path.join(STUDIO_ROOT, 'snapshots', name, file);
          if (opts.update || !fs.existsSync(snap)) {
            fs.mkdirSync(path.dirname(snap), { recursive: true });
            fs.copyFileSync(output, snap);
            console.log(`snapshot written: ${path.relative(STUDIO_ROOT, snap)}`);
          } else {
            const d = diffRatio(buf, fs.readFileSync(snap));
            if (d > LIMITS.diff) errors.push(`${where}: differs from snapshot by ${(d * 100).toFixed(2)}%`);
          }
        }
      }
      console.log(`checked ${name}`);
    }
  } finally {
    fs.rmSync(publicDir, { recursive: true, force: true });
  }
  return errors;
}

async function main() {
  const args = process.argv.slice(2);
  const update = args.includes('--update');
  const all = args.includes('--all');
  const names = all ? Object.keys(getPack('flat-vector').components).sort() : args.filter((a) => !a.startsWith('--'));
  if (names.length === 0) {
    console.error('usage: check-component <Name...> | --all [--update]');
    process.exit(2);
  }
  const errors = await checkComponents(names, { update });
  if (errors.length) {
    errors.forEach((e) => console.error(`FAIL ${e}`));
    process.exit(1);
  }
  console.log(`OK: ${names.length} component(s)`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
```

- [ ] **Step 8: Cập nhật .gitignore ở gốc repo**

Thêm vào cuối `.gitignore`:

```
# Studio
studio/out/
studio/fixtures/**/renders/
studio/fixtures/**/shorts/
studio/fixtures/**/*.png
```

- [ ] **Step 9: Chạy check cho 3 component**

```bash
npm run check-component -- TitleCard ChapterCard StatNumber
npm run check-component -- TitleCard ChapterCard StatNumber
```

Expected: lần 1 ghi snapshot và in `OK: 3 component(s)`; lần 2 so snapshot và vẫn `OK`. Mở vài PNG trong `studio/out/check/` để chắc hình đúng (chữ hiện, font Inter, không bị cắt). Nếu kiểm tra mép báo lỗi oan, sửa component, không nới ngưỡng.

- [ ] **Step 10: Chạy toàn bộ test và commit**

```bash
npx vitest run && npm run typecheck
cd .. && git add .gitignore studio/core studio/src studio/scripts studio/snapshots studio/tests studio/package.json studio/package-lock.json
git commit -m "feat(studio): component preview and check-component with pixel and snapshot checks

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Component cảnh: LabeledObjectScene, BackdropSet, VehicleSet, PeopleSilhouettes, CalloutArrow

**Files:**
- Create: `studio/packs/styles/flat-vector/components/{LabeledObjectScene,BackdropSet,VehicleSet,PeopleSilhouettes,CalloutArrow}.tsx`
- Modify: `studio/packs/styles/flat-vector/index.ts`, `registry.json` (sinh lại), `studio/schema/episode.schema.json` (sinh lại nếu đổi)
- Create (sinh ra): `studio/snapshots/<5 component>/*.png`
- Test: `studio/tests/registry.test.ts` đã có sẵn kiểm tra exampleProps và đồng bộ registry; check-component cho 5 component.

**Interfaces:**
- Consumes: `defineComponent` (Task 4), `useLayout` (Task 4), `tokens`, `objectSchema`, `hexColor`, `useEnter`, `SafeArea`, `FitText`, `FluentObject` (Task 4).
- Produces: 5 component trong `flatVector.components` với tên đúng như trên.

- [ ] **Step 1: Viết LabeledObjectScene.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, FluentObject, SafeArea, objectSchema, useEnter } from '../ui';

const schema = z.object({
  items: z.array(z.object({ object: objectSchema, label: z.string().min(1).max(30) })).min(1).max(4),
});
type Props = z.infer<typeof schema>;

const Item: React.FC<{ object: string; label: string; size: number; delay: number }> = ({ object, label, size, delay }) => {
  const { u } = useLayout();
  const t = useEnter(delay);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1.5 * u, opacity: t }}>
      <FluentObject slug={object} size={size} style={{ transform: `scale(${0.6 + 0.4 * t})` }} />
      <FitText text={label} maxWidth={size * 1.4} maxSize={4 * u} weight={700} />
    </div>
  );
};

const LabeledObjectScene: React.FC<Props> = ({ items }) => {
  const { safe, u, aspect } = useLayout();
  const n = items.length;
  const perRow = aspect === '16:9' ? n : Math.min(n, 2);
  const rows = Math.ceil(n / perRow);
  const size = Math.min((safe.w / perRow) * 0.6, (safe.h / rows) * 0.55);
  return (
    <AbsoluteFill>
      <SafeArea>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: `repeat(${perRow}, ${size * 1.5}px)`,
            justifyContent: 'center',
            rowGap: 4 * u,
          }}
        >
          {items.map((it, i) => (
            <Item key={i} object={it.object} label={it.label} size={size} delay={i * 6} />
          ))}
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: LabeledObjectScene,
  meta: {
    name: 'LabeledObjectScene',
    description: 'One to four objects (Fluent icons) with labels, popping in one by one. Use to introduce the things a sentence talks about.',
    aspects: ['16:9', '9:16'],
    exampleProps: {
      items: [
        { object: 'school', label: 'School' },
        { object: 'bus', label: 'Bus' },
        { object: 'house', label: 'Home' },
      ],
    },
  },
});
```

- [ ] **Step 2: Viết BackdropSet.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, random, useCurrentFrame } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { tokens } from '../tokens';

const schema = z.object({ scene: z.enum(['street', 'interior', 'sky', 'sea', 'rail']).default('street') });
type Props = z.infer<typeof schema>;

const W = 1600;
const H = 900;
const c = tokens.colors;

const Street: React.FC<{ frame: number }> = ({ frame }) => {
  const shades = ['#D9CFC1', '#CBBFAF', '#E5DCCF'];
  const dashOffset = (frame * 4) % 160;
  return (
    <>
      <rect width={W} height={H} fill={c.sky} />
      {Array.from({ length: 13 }, (_, i) => {
        const w = 110 + random(`street-w-${i}`) * 60;
        const h = 220 + random(`street-h-${i}`) * 300;
        const x = i * 130 - 30;
        const y = 620 - h;
        return (
          <g key={i}>
            <rect x={x} y={y} width={w} height={h} fill={shades[i % 3]} />
            {Array.from({ length: Math.floor(h / 70) }, (_, r) => (
              <g key={r} opacity={0.7}>
                <rect x={x + 18} y={y + 24 + r * 70} width={26} height={34} fill={c.white} />
                <rect x={x + w - 44} y={y + 24 + r * 70} width={26} height={34} fill={c.white} />
              </g>
            ))}
          </g>
        );
      })}
      <rect y={620} width={W} height={24} fill="#BDB3A6" />
      <rect y={644} width={W} height={H - 644} fill={c.road} />
      {Array.from({ length: 12 }, (_, k) => (
        <rect key={k} x={k * 160 - dashOffset} y={762} width={80} height={10} fill={c.white} opacity={0.85} />
      ))}
    </>
  );
};

const Interior: React.FC<{ frame: number }> = () => (
  <>
    <rect width={W} height={H} fill="#EFE3CF" />
    <rect y={640} width={W} height={H - 640} fill="#C79A6B" />
    <rect y={628} width={W} height={14} fill="#A77B50" />
    <rect x={1080} y={150} width={340} height={280} fill={c.sky} stroke={c.white} strokeWidth={14} />
    <line x1={1250} y1={150} x2={1250} y2={430} stroke={c.white} strokeWidth={10} />
    <rect x={240} y={200} width={220} height={160} fill={c.accent2} opacity={0.35} stroke="#A77B50" strokeWidth={10} />
    <rect x={560} y={520} width={420} height={120} rx={18} fill={c.accent} opacity={0.85} />
  </>
);

const Sky: React.FC<{ frame: number }> = ({ frame }) => (
  <>
    <rect width={W} height={H} fill={c.sky} />
    <circle cx={1320} cy={180} r={80} fill="#FFE08A" />
    {Array.from({ length: 6 }, (_, i) => {
      const speed = 0.4 + random(`cloud-s-${i}`) * 0.6;
      const x = ((random(`cloud-x-${i}`) * 1900 + frame * speed) % 1900) - 150;
      const y = 80 + random(`cloud-y-${i}`) * 420;
      const s = 0.7 + random(`cloud-k-${i}`) * 0.6;
      return (
        <g key={i} transform={`translate(${x} ${y}) scale(${s})`} fill={c.white}>
          <ellipse cx={0} cy={20} rx={90} ry={34} />
          <ellipse cx={-40} cy={10} rx={50} ry={36} />
          <ellipse cx={35} cy={0} rx={55} ry={44} />
        </g>
      );
    })}
  </>
);

const Sea: React.FC<{ frame: number }> = ({ frame }) => (
  <>
    <rect width={W} height={H} fill={c.sky} />
    <rect y={480} width={W} height={H - 480} fill={c.water} />
    {[0, 1, 2].map((k) => {
      const y = 540 + k * 120;
      let d = `M0 ${y}`;
      for (let x = 40; x <= W; x += 40) d += ` L${x} ${(y + Math.sin(x / 90 + frame / 12 + k) * 10).toFixed(1)}`;
      return <path key={k} d={d} stroke={c.white} strokeWidth={6} fill="none" opacity={0.5} />;
    })}
  </>
);

const Rail: React.FC<{ frame: number }> = ({ frame }) => (
  <>
    <rect width={W} height={H} fill={c.sky} />
    <rect y={600} width={W} height={H - 600} fill="#B9C98A" />
    <rect y={690} width={W} height={130} fill="#8E8A84" />
    {Array.from({ length: 29 }, (_, k) => (
      <rect key={k} x={k * 60 - ((frame * 6) % 60)} y={700} width={22} height={110} fill="#6E5A44" />
    ))}
    <rect y={715} width={W} height={10} fill="#5B5B63" />
    <rect y={785} width={W} height={10} fill="#5B5B63" />
  </>
);

const SCENES = { street: Street, interior: Interior, sky: Sky, sea: Sea, rail: Rail } as const;

const BackdropSet: React.FC<Props> = ({ scene }) => {
  const frame = useCurrentFrame();
  const Scene = SCENES[scene];
  return (
    <AbsoluteFill>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" height="100%" preserveAspectRatio="xMidYMax slice">
        <Scene frame={frame} />
      </svg>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: BackdropSet,
  meta: {
    name: 'BackdropSet',
    description: 'Full-frame flat background: street, interior, sky, sea or rail. Put it as the first layer, then objects on top.',
    aspects: ['16:9', '9:16'],
    fullBleed: true,
    exampleProps: { scene: 'street' },
  },
});
```

- [ ] **Step 3: Viết VehicleSet.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { FluentObject, objectSchema } from '../ui';

const schema = z.object({
  object: objectSchema.default('bus'),
  motion: z.enum(['drive-in', 'drive-through', 'idle']).default('drive-in'),
  size: z.number().min(10).max(70).default(32),
  flip: z.boolean().default(false),
  /** Vertical position of the vehicle's bottom edge, percent of frame height. */
  lane: z.number().min(20).max(100).default(78),
});
type Props = z.infer<typeof schema>;

const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

const VehicleSet: React.FC<Props> = ({ object, motion, size, flip, lane }) => {
  const { width, height, u } = useLayout();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const px = size * u;
  const center = width / 2 - px / 2;
  let x = center;
  if (motion === 'drive-in') {
    x = interpolate(frame, [0, 1.5 * fps], [-px, center], { ...clamp, easing: Easing.out(Easing.cubic) });
  } else if (motion === 'drive-through') {
    x = interpolate(frame, [0, 4 * fps], [-px, width], clamp);
  }
  if (flip) x = width - px - x;
  const bob = Math.sin(frame / 3) * 0.3 * u;
  return (
    <AbsoluteFill>
      <div style={{ position: 'absolute', left: x, top: (lane / 100) * height - px + bob, transform: flip ? 'scaleX(-1)' : undefined }}>
        <FluentObject slug={object} size={px} />
      </div>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: VehicleSet,
  meta: {
    name: 'VehicleSet',
    description: 'A vehicle (any Fluent object) that drives in, drives through or idles on a lane. Pair with BackdropSet street or rail.',
    aspects: ['16:9', '9:16'],
    exampleProps: { object: 'bus', motion: 'idle', size: 32 },
  },
});
```

- [ ] **Step 4: Viết PeopleSilhouettes.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, random } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { hexColor, useEnter } from '../ui';

const schema = z.object({
  count: z.number().int().min(1).max(30).default(5),
  arrangement: z.enum(['row', 'crowd']).default('row'),
  color: hexColor.optional(),
  /** Index of one person drawn in the accent color. */
  highlight: z.number().int().min(0).max(29).optional(),
});
type Props = z.infer<typeof schema>;

const Person: React.FC<{ x: number; y: number; h: number; fill: string; opacity: number; delay: number }> = ({
  x,
  y,
  h,
  fill,
  opacity,
  delay,
}) => {
  const t = useEnter(delay);
  const w = h * 0.4;
  return (
    <svg
      viewBox="0 0 40 100"
      width={w}
      height={h}
      style={{ position: 'absolute', left: x, top: y + (1 - t) * h * 0.2, opacity: opacity * t }}
    >
      <circle cx={20} cy={14} r={11} fill={fill} />
      <path d="M4 100 L4 46 Q4 30 20 30 Q36 30 36 46 L36 100 Z" fill={fill} />
    </svg>
  );
};

const PeopleSilhouettes: React.FC<Props> = ({ count, arrangement, color, highlight }) => {
  const { safe } = useLayout();
  const base = color ?? tokens.colors.ink;
  const bottom = safe.y + safe.h;
  const people = Array.from({ length: count }, (_, i) => {
    if (arrangement === 'row') {
      const h = Math.min(safe.h * 0.45, (safe.w / count) * 2.2);
      const slot = safe.w / count;
      return { i, x: safe.x + slot * (i + 0.5) - h * 0.2, y: bottom - h, h, depth: 1 };
    }
    const rx = random(`crowd-x-${i}`);
    const ry = random(`crowd-y-${i}`);
    const depth = 0.6 + 0.4 * ry;
    const h = safe.h * 0.35 * depth;
    return { i, x: safe.x + rx * (safe.w - h * 0.4), y: bottom - h - (1 - ry) * safe.h * 0.3, h, depth };
  }).sort((a, b) => a.depth - b.depth);
  return (
    <AbsoluteFill>
      {people.map((p) => (
        <Person
          key={p.i}
          x={p.x}
          y={p.y}
          h={p.h}
          fill={p.i === highlight ? tokens.colors.accent : base}
          opacity={0.55 + 0.45 * p.depth}
          delay={p.i * 2}
        />
      ))}
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: PeopleSilhouettes,
  meta: {
    name: 'PeopleSilhouettes',
    description: 'Simple people silhouettes in a row or a crowd; one can be highlighted. Use for "people", "workers", "passengers", statistics about groups.',
    aspects: ['16:9', '9:16'],
    exampleProps: { count: 7, arrangement: 'row', highlight: 3 },
  },
});
```

- [ ] **Step 5: Viết CalloutArrow.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, interpolate, useCurrentFrame } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { useEnter } from '../ui';

const point = z.object({ x: z.number().min(0).max(100), y: z.number().min(0).max(100) });
const schema = z.object({
  /** Point to highlight, percent of the frame. */
  target: point,
  label: z.string().min(1).max(40),
  /** Where the label sits, percent of the frame; default is toward the center. */
  from: point.optional(),
});
type Props = z.infer<typeof schema>;

const CalloutArrow: React.FC<Props> = ({ target, label, from }) => {
  const { width, height, u, safe } = useLayout();
  const frame = useCurrentFrame();
  const appear = useEnter();
  const f = from ?? {
    x: target.x < 50 ? target.x + 22 : target.x - 22,
    y: target.y < 50 ? target.y + 18 : target.y - 18,
  };
  const fontSize = 3.6 * u;
  const boxW = label.length * fontSize * 0.6 + 3 * u;
  const boxH = fontSize + 2 * u;
  const bx = Math.min(Math.max((f.x / 100) * width - boxW / 2, safe.x), safe.x + safe.w - boxW);
  const by = Math.min(Math.max((f.y / 100) * height - boxH / 2, safe.y), safe.y + safe.h - boxH);
  const sx = bx + boxW / 2;
  const sy = by + boxH / 2;
  const tx = (target.x / 100) * width;
  const ty = (target.y / 100) * height;
  const p = interpolate(frame, [6, 24], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const ex = sx + (tx - sx) * p;
  const ey = sy + (ty - sy) * p;
  const angle = (Math.atan2(ty - sy, tx - sx) * 180) / Math.PI;
  const head = 2.4 * u;
  return (
    <AbsoluteFill>
      <svg width={width} height={height} style={{ position: 'absolute', inset: 0 }}>
        <line x1={sx} y1={sy} x2={ex} y2={ey} stroke={tokens.colors.accent} strokeWidth={0.7 * u} strokeLinecap="round" />
        {p > 0.95 ? (
          <polygon
            points={`0,0 ${-head},${-head * 0.6} ${-head},${head * 0.6}`}
            fill={tokens.colors.accent}
            transform={`translate(${tx} ${ty}) rotate(${angle})`}
          />
        ) : null}
        {p > 0.95 ? <circle cx={tx} cy={ty} r={1.2 * u} fill="none" stroke={tokens.colors.accent} strokeWidth={0.5 * u} /> : null}
      </svg>
      <div
        style={{
          position: 'absolute',
          left: bx,
          top: by,
          width: boxW,
          height: boxH,
          opacity: appear,
          transform: `scale(${0.8 + 0.2 * appear})`,
          background: tokens.colors.ink,
          color: tokens.colors.white,
          borderRadius: u,
          fontFamily: tokens.font.family,
          fontWeight: 700,
          fontSize,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          whiteSpace: 'nowrap',
        }}
      >
        {label}
      </div>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: CalloutArrow,
  meta: {
    name: 'CalloutArrow',
    description: 'A label with an arrow drawn to a point on screen (percent coordinates). Use on top of a scene to name a detail.',
    aspects: ['16:9', '9:16'],
    exampleProps: { target: { x: 62, y: 55 }, label: 'Stop arm' },
  },
});
```

- [ ] **Step 6: Đăng ký vào pack**

Sửa `studio/packs/styles/flat-vector/index.ts` thành:

```ts
import type { StyleComponent, StylePack } from '../../../core/pack';
import BackdropSet from './components/BackdropSet';
import CalloutArrow from './components/CalloutArrow';
import ChapterCard from './components/ChapterCard';
import LabeledObjectScene from './components/LabeledObjectScene';
import PeopleSilhouettes from './components/PeopleSilhouettes';
import StatNumber from './components/StatNumber';
import TitleCard from './components/TitleCard';
import VehicleSet from './components/VehicleSet';
import { tokens } from './tokens';

const components: StyleComponent[] = [
  TitleCard,
  ChapterCard,
  StatNumber,
  LabeledObjectScene,
  BackdropSet,
  VehicleSet,
  PeopleSilhouettes,
  CalloutArrow,
];

export const flatVector: StylePack = {
  name: 'flat-vector',
  tokens,
  components: Object.fromEntries(components.map((c) => [c.meta.name, c])),
};

export default flatVector;
```

- [ ] **Step 7: Sinh registry, test, check 5 component**

```bash
npm run build-registry && npx vitest run && npm run typecheck
npm run check-component -- LabeledObjectScene BackdropSet VehicleSet PeopleSilhouettes CalloutArrow
npm run check-component -- LabeledObjectScene BackdropSet VehicleSet PeopleSilhouettes CalloutArrow
```

Expected: test PASS; check lần 1 ghi snapshot, lần 2 `OK: 5 component(s)`. Xem PNG trong `out/check/` cho cả 16:9 và 9:16 (người không bị cắt, mũi tên chỉ đúng chỗ, xe nằm trên đường).

- [ ] **Step 8: Commit**

```bash
cd .. && git add studio/packs studio/schema studio/snapshots
git commit -m "feat(studio): scene components (objects, backdrops, vehicles, people, callouts)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Component thông tin: USMap, Timeline, Comparison, Quote, RankList, Captions

**Files:**
- Create: `studio/core/episode-context.tsx`
- Create: `studio/packs/styles/flat-vector/components/{USMap,Timeline,Comparison,Quote,RankList,Captions}.tsx`
- Modify: `studio/packs/styles/flat-vector/index.ts`, `registry.json` (sinh lại)
- Create (sinh ra): `studio/snapshots/<6 component>/*.png`

**Interfaces:**
- Consumes: như Task 6; `captionLineAt`, `sampleWords` (Task 2); `Word` (Task 1); bản đồ `assets/maps/us-states.json` (Task 3).
- Produces: `type EpisodeContextValue = { words: Word[]; sceneStartFrame: number }`, `EpisodeContextProvider`, `useEpisodeContext()`; 6 component trong pack (tổng 14).

- [ ] **Step 1: Viết core/episode-context.tsx**

```tsx
import { createContext, useContext } from 'react';
import type { Word } from './timing';

export type EpisodeContextValue = {
  words: Word[];
  /** Absolute frame where the current scene starts; Captions adds it to the local frame. */
  sceneStartFrame: number;
};

const Ctx = createContext<EpisodeContextValue>({ words: [], sceneStartFrame: 0 });

export const EpisodeContextProvider = Ctx.Provider;
export const useEpisodeContext = () => useContext(Ctx);
```

- [ ] **Step 2: Viết USMap.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import map from '../assets/maps/us-states.json';
import { tokens } from '../tokens';
import { hexColor } from '../ui';

const CODES = map.states.map((s) => s.code) as [string, ...string[]];
const stateCode = z.enum(CODES);

const schema = z.object({
  highlight: z.array(stateCode).max(51).default([]),
  labels: z.array(z.object({ state: stateCode, text: z.string().min(1).max(24) })).max(8).default([]),
  mode: z.enum(['fill', 'pulse']).default('fill'),
  color: hexColor.optional(),
});
type Props = z.infer<typeof schema>;

const USMap: React.FC<Props> = ({ highlight, labels, mode, color }) => {
  const { safe, u } = useLayout();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const scale = Math.min(safe.w / map.width, safe.h / map.height) * 0.95;
  const w = map.width * scale;
  const h = map.height * scale;
  const fill = color ?? tokens.colors.accent;
  const order = new Map(highlight.map((c, i) => [c, i]));
  const byCode = new Map(map.states.map((s) => [s.code, s]));
  const pulse = 1.5 + Math.sin(frame / 6) * 1.2;
  return (
    <AbsoluteFill>
      <svg
        viewBox={`0 0 ${map.width} ${map.height}`}
        width={w}
        height={h}
        style={{ position: 'absolute', left: safe.x + (safe.w - w) / 2, top: safe.y + (safe.h - h) / 2 }}
      >
        {map.states.map((s) => {
          const idx = order.get(s.code);
          const t = idx === undefined ? 0 : spring({ frame: frame - 6 - idx * 3, fps, config: { damping: 200 } });
          return (
            <g key={s.code}>
              <path d={s.d} fill={tokens.colors.landBase} stroke={tokens.colors.white} strokeWidth={0.8} />
              {idx !== undefined ? (
                <path
                  d={s.d}
                  fill={fill}
                  opacity={t}
                  stroke={mode === 'pulse' ? tokens.colors.ink : tokens.colors.white}
                  strokeWidth={mode === 'pulse' ? pulse : 0.8}
                />
              ) : null}
            </g>
          );
        })}
        {labels.map((l, i) => {
          const s = byCode.get(l.state);
          if (!s) return null;
          const t = spring({ frame: frame - 14 - i * 4, fps, config: { damping: 200 } });
          return (
            <text
              key={i}
              x={s.cx}
              y={s.cy}
              textAnchor="middle"
              dominantBaseline="middle"
              opacity={t}
              fontFamily={tokens.font.family}
              fontWeight={900}
              fontSize={(3 * u) / scale}
              fill={tokens.colors.ink}
              stroke={tokens.colors.white}
              strokeWidth={(0.6 * u) / scale}
              paintOrder="stroke"
            >
              {l.text}
            </text>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: USMap,
  meta: {
    name: 'USMap',
    description: 'Map of the 50 US states plus DC. Highlight states by postal code (e.g. "TX") and add short labels. Use for anything about states or regions.',
    aspects: ['16:9', '9:16'],
    exampleProps: { highlight: ['NY', 'CA', 'TX'], labels: [{ state: 'TX', text: 'Strictest fines' }], mode: 'fill' },
  },
});
```

- [ ] **Step 3: Viết Timeline.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { useEnter } from '../ui';

const schema = z.object({
  events: z.array(z.object({ year: z.string().min(1).max(12), label: z.string().min(1).max(40) })).min(2).max(8),
});
type Props = z.infer<typeof schema>;

const Event: React.FC<{ x: number; y: number; year: string; label: string; index: number; vertical: boolean }> = ({
  x,
  y,
  year,
  label,
  index,
  vertical,
}) => {
  const { u } = useLayout();
  const { fps } = useVideoConfig();
  const t = useEnter(Math.round(0.5 * fps + index * 0.5 * fps));
  const above = !vertical && index % 2 === 0;
  const textStyle: React.CSSProperties = {
    position: 'absolute',
    fontFamily: tokens.font.family,
    color: tokens.colors.ink,
    opacity: t,
    width: vertical ? undefined : 22 * u,
    textAlign: vertical ? 'left' : 'center',
    left: vertical ? x + 3 * u : x - 11 * u,
    top: vertical ? y - 3.2 * u : above ? y - 12 * u : y + 3 * u,
  };
  return (
    <>
      <div
        style={{
          position: 'absolute',
          left: x - 1.4 * u,
          top: y - 1.4 * u,
          width: 2.8 * u,
          height: 2.8 * u,
          borderRadius: '50%',
          background: tokens.colors.accent,
          transform: `scale(${t})`,
        }}
      />
      <div style={textStyle}>
        <div style={{ fontWeight: 900, fontSize: 4 * u }}>{year}</div>
        <div style={{ fontWeight: 400, fontSize: 2.6 * u, lineHeight: 1.2 }}>{label}</div>
      </div>
    </>
  );
};

const Timeline: React.FC<Props> = ({ events }) => {
  const { safe, u, aspect } = useLayout();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = interpolate(frame, [0, 0.8 * fps], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const vertical = aspect === '9:16';
  const n = events.length;
  const lineX = safe.x + safe.w * 0.15;
  const lineY = safe.y + safe.h / 2;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: 'absolute',
          background: tokens.colors.ink,
          left: vertical ? lineX - 0.25 * u : safe.x,
          top: vertical ? safe.y : lineY - 0.25 * u,
          width: vertical ? 0.5 * u : safe.w * p,
          height: vertical ? safe.h * p : 0.5 * u,
          borderRadius: u,
        }}
      />
      {events.map((e, i) => {
        const along = (i + 0.5) / n;
        return (
          <Event
            key={i}
            index={i}
            vertical={vertical}
            year={e.year}
            label={e.label}
            x={vertical ? lineX : safe.x + safe.w * along}
            y={vertical ? safe.y + safe.h * along : lineY}
          />
        );
      })}
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: Timeline,
  meta: {
    name: 'Timeline',
    description: 'Two to eight dated events revealed along a line (horizontal in 16:9, vertical in 9:16). Use for history and sequences of laws or events.',
    aspects: ['16:9', '9:16'],
    exampleProps: {
      events: [
        { year: '1939', label: 'National Chrome Yellow' },
        { year: '1974', label: 'Federal safety standards' },
        { year: '1977', label: 'Crash tests required' },
        { year: '2024', label: 'Electric fleets' },
      ],
    },
  },
});
```

- [ ] **Step 4: Viết Comparison.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, FluentObject, objectSchema, useEnter } from '../ui';

const side = z.object({
  title: z.string().min(1).max(30),
  object: objectSchema.optional(),
  points: z.array(z.string().min(1).max(50)).max(4).default([]),
});
const schema = z.object({ left: side, right: side });
type Props = z.infer<typeof schema>;
type Side = z.infer<typeof side>;

const Column: React.FC<{ data: Side; box: { x: number; y: number; w: number; h: number }; fromLeft: boolean; delay: number }> = ({
  data,
  box,
  fromLeft,
  delay,
}) => {
  const { u } = useLayout();
  const t = useEnter(delay);
  return (
    <div
      style={{
        position: 'absolute',
        left: box.x,
        top: box.y,
        width: box.w,
        height: box.h,
        opacity: t,
        transform: `translateX(${(1 - t) * (fromLeft ? -6 : 6) * u}px)`,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 1.6 * u,
        background: tokens.colors.white,
        borderRadius: 2 * u,
      }}
    >
      {data.object ? <FluentObject slug={data.object} size={Math.min(14 * u, box.h * 0.35)} /> : null}
      <FitText text={data.title} maxWidth={box.w * 0.85} maxSize={5 * u} weight={900} />
      {data.points.map((pt, i) => (
        <div
          key={i}
          style={{
            fontFamily: tokens.font.family,
            fontSize: 2.8 * u,
            color: tokens.colors.ink,
            maxWidth: box.w * 0.85,
            textAlign: 'center',
          }}
        >
          {pt}
        </div>
      ))}
    </div>
  );
};

const Comparison: React.FC<Props> = ({ left, right }) => {
  const { safe, u, aspect } = useLayout();
  const vs = useEnter(12);
  const gap = 6 * u;
  const horizontal = aspect === '16:9';
  const a = horizontal
    ? { x: safe.x, y: safe.y, w: (safe.w - gap) / 2, h: safe.h }
    : { x: safe.x, y: safe.y, w: safe.w, h: (safe.h - gap) / 2 };
  const b = horizontal ? { ...a, x: safe.x + a.w + gap } : { ...a, y: safe.y + a.h + gap };
  const cx = horizontal ? safe.x + safe.w / 2 : safe.x + safe.w / 2;
  const cy = horizontal ? safe.y + safe.h / 2 : safe.y + a.h + gap / 2;
  const d = 9 * u;
  return (
    <AbsoluteFill>
      <Column data={left} box={a} fromLeft delay={0} />
      <Column data={right} box={b} fromLeft={false} delay={6} />
      <div
        style={{
          position: 'absolute',
          left: cx - d / 2,
          top: cy - d / 2,
          width: d,
          height: d,
          borderRadius: '50%',
          background: tokens.colors.accent,
          color: tokens.colors.white,
          fontFamily: tokens.font.family,
          fontWeight: 900,
          fontSize: 3.6 * u,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          transform: `scale(${vs})`,
        }}
      >
        VS
      </div>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: Comparison,
  meta: {
    name: 'Comparison',
    description: 'Two sides compared, each with a title, an optional object and up to four short points. Use for "X vs Y" and before/after.',
    aspects: ['16:9', '9:16'],
    exampleProps: {
      left: { title: 'School bus', object: 'bus', points: ['Built like a tank', 'Strict inspections'] },
      right: { title: 'Family car', object: 'automobile', points: ['Seatbelts', 'Crumple zones'] },
    },
  },
});
```

- [ ] **Step 5: Viết Quote.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, interpolate, useCurrentFrame } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { SafeArea } from '../ui';

const schema = z.object({ text: z.string().min(1).max(220), source: z.string().min(1).max(60) });
type Props = z.infer<typeof schema>;

const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

const Quote: React.FC<Props> = ({ text, source }) => {
  const { safe, u } = useLayout();
  const frame = useCurrentFrame();
  const words = text.split(/\s+/).filter(Boolean);
  const size = Math.max(3.4 * u, Math.min(6.5 * u, 6.5 * u * Math.sqrt(90 / text.length)));
  const sourceAt = words.length * 2 + 6;
  return (
    <AbsoluteFill>
      <SafeArea>
        <div style={{ position: 'relative', width: safe.w * 0.8 }}>
          <div
            style={{
              position: 'absolute',
              left: -2 * u,
              top: -9 * u,
              fontFamily: tokens.font.family,
              fontWeight: 900,
              fontSize: 18 * u,
              color: tokens.colors.accent,
              opacity: 0.9,
              lineHeight: 1,
            }}
          >
            “
          </div>
          <div style={{ fontFamily: tokens.font.family, fontWeight: 700, fontSize: size, lineHeight: 1.25, color: tokens.colors.ink }}>
            {words.map((w, i) => (
              <span key={i} style={{ opacity: interpolate(frame, [i * 2, i * 2 + 8], [0.15, 1], clamp) }}>
                {w}{' '}
              </span>
            ))}
          </div>
          <div
            style={{
              marginTop: 3 * u,
              fontFamily: tokens.font.family,
              fontSize: 3 * u,
              color: tokens.colors.muted,
              opacity: interpolate(frame, [sourceAt, sourceAt + 10], [0, 1], clamp),
            }}
          >
            — {source}
          </div>
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: Quote,
  meta: {
    name: 'Quote',
    description: 'A short quotation revealed word by word, with its source. Use for direct quotes from laws, officials or documents.',
    aspects: ['16:9', '9:16'],
    exampleProps: { text: 'The safest way to get to school is on a school bus.', source: 'NHTSA' },
  },
});
```

- [ ] **Step 6: Viết RankList.tsx**

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';
import { FitText, useEnter } from '../ui';

const schema = z.object({
  title: z.string().max(60).optional(),
  items: z
    .array(z.object({ rank: z.number().int().min(1).max(999), label: z.string().min(1).max(40), value: z.string().max(16).optional() }))
    .min(2)
    .max(10),
});
type Props = z.infer<typeof schema>;
type Item = z.infer<typeof schema>['items'][number];

const Row: React.FC<{ item: Item; y: number; h: number; index: number }> = ({ item, y, h, index }) => {
  const { safe, u } = useLayout();
  const { fps } = useVideoConfig();
  const t = useEnter(Math.round(index * 0.3 * fps));
  const badge = h * 0.7;
  return (
    <div
      style={{
        position: 'absolute',
        left: safe.x,
        top: y,
        width: safe.w,
        height: h * 0.86,
        opacity: t,
        transform: `translateX(${(1 - t) * 8 * u}px)`,
        display: 'flex',
        alignItems: 'center',
        gap: 2 * u,
        background: tokens.colors.white,
        borderRadius: u,
        padding: `0 ${2 * u}px`,
        boxSizing: 'border-box',
        fontFamily: tokens.font.family,
      }}
    >
      <div
        style={{
          width: badge,
          height: badge,
          borderRadius: '50%',
          background: tokens.colors.accent,
          color: tokens.colors.white,
          fontWeight: 900,
          fontSize: badge * 0.45,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
        }}
      >
        {item.rank}
      </div>
      <div style={{ flex: 1, overflow: 'hidden' }}>
        <FitText text={item.label} maxWidth={safe.w * 0.6} maxSize={Math.min(4 * u, h * 0.42)} weight={700} style={{ textAlign: 'left' }} />
      </div>
      {item.value ? (
        <div style={{ fontWeight: 900, fontSize: Math.min(4 * u, h * 0.42), color: tokens.colors.accent2 }}>{item.value}</div>
      ) : null}
    </div>
  );
};

const RankList: React.FC<Props> = ({ title, items }) => {
  const { safe, u } = useLayout();
  const titleH = title ? 8 * u : 0;
  const rowH = Math.min((safe.h - titleH) / items.length, 11 * u);
  const top = safe.y + titleH + (safe.h - titleH - rowH * items.length) / 2;
  return (
    <AbsoluteFill>
      {title ? (
        <div style={{ position: 'absolute', left: safe.x, top: safe.y, width: safe.w }}>
          <FitText text={title} maxWidth={safe.w} maxSize={5 * u} weight={900} />
        </div>
      ) : null}
      {items.map((it, i) => (
        <Row key={i} item={it} index={i} y={top + i * rowH} h={rowH} />
      ))}
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: RankList,
  meta: {
    name: 'RankList',
    description: 'A ranked list of 2 to 10 items with optional values, revealed one row at a time. Use for top-N lists and rankings.',
    aspects: ['16:9', '9:16'],
    exampleProps: {
      title: 'Most common violations',
      items: [
        { rank: 1, label: 'Passing a stopped bus', value: '41%' },
        { rank: 2, label: 'Speeding in school zones', value: '27%' },
        { rank: 3, label: 'Ignoring crossing guards', value: '12%' },
      ],
    },
  },
});
```

- [ ] **Step 7: Viết Captions.tsx**

```tsx
import React, { useMemo } from 'react';
import { z } from 'zod';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { defineComponent } from '../../../../core/pack';
import { captionLineAt, sampleWords } from '../../../../core/captions';
import { useEpisodeContext } from '../../../../core/episode-context';
import { useLayout } from '../../../../core/layout-context';
import { tokens } from '../tokens';

const schema = z.object({
  style: z.enum(['bar', 'karaoke']).default('bar'),
  /** Used only when the episode provides no words (previews). */
  sampleText: z.string().max(200).optional(),
});
type Props = z.infer<typeof schema>;

const Captions: React.FC<Props> = ({ style, sampleText }) => {
  const { safe, u, height } = useLayout();
  const { words: ctxWords, sceneStartFrame } = useEpisodeContext();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const words = useMemo(() => (ctxWords.length ? ctxWords : sampleWords(sampleText ?? '')), [ctxWords, sampleText]);
  const line = captionLineAt(words, (frame + sceneStartFrame) / fps);
  if (!line) return null;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: 'absolute',
          left: safe.x,
          width: safe.w,
          bottom: height - (safe.y + safe.h),
          display: 'flex',
          justifyContent: 'center',
        }}
      >
        <div
          style={{
            background: 'rgba(20,20,24,0.82)',
            borderRadius: 1.2 * u,
            padding: `${u}px ${2 * u}px`,
            fontFamily: tokens.font.family,
            fontWeight: 700,
            fontSize: 4.2 * u,
            color: tokens.colors.white,
            textAlign: 'center',
            maxWidth: safe.w,
          }}
        >
          {line.words.map((w, i) => (
            <span key={i} style={{ color: style === 'karaoke' && i === line.activeIndex ? tokens.colors.highlight : undefined }}>
              {w.word}{i < line.words.length - 1 ? ' ' : ''}
            </span>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export default defineComponent({
  schema,
  Component: Captions,
  meta: {
    name: 'Captions',
    description: 'Burned-in subtitles timed to the narration words. Episodes add it automatically when captions are on; only use it as a layer for special cases.',
    aspects: ['16:9', '9:16'],
    previewSeconds: 3,
    exampleProps: { style: 'karaoke', sampleText: 'Every school bus in America has the same color for a reason' },
  },
});
```

- [ ] **Step 8: Đăng ký 6 component vào pack**

Trong `studio/packs/styles/flat-vector/index.ts`, thêm 6 import và nối vào mảng `components`:

```ts
import Captions from './components/Captions';
import Comparison from './components/Comparison';
import Quote from './components/Quote';
import RankList from './components/RankList';
import Timeline from './components/Timeline';
import USMap from './components/USMap';
```

```ts
const components: StyleComponent[] = [
  TitleCard,
  ChapterCard,
  StatNumber,
  LabeledObjectScene,
  BackdropSet,
  VehicleSet,
  PeopleSilhouettes,
  CalloutArrow,
  USMap,
  Timeline,
  Comparison,
  Quote,
  RankList,
  Captions,
];
```

- [ ] **Step 9: Sinh registry, test, check 6 component**

```bash
npm run build-registry && npx vitest run && npm run typecheck
npm run check-component -- USMap Timeline Comparison Quote RankList Captions
npm run check-component -- USMap Timeline Comparison Quote RankList Captions
```

Expected: test PASS (pack có 14 component); check lần 2 `OK: 6 component(s)`. Xem PNG: bản đồ đủ bang và nhãn đọc được, timeline dọc ở 9:16, phụ đề nằm trong vùng an toàn.

- [ ] **Step 10: Commit**

```bash
cd .. && git add studio/core studio/packs studio/schema studio/snapshots
git commit -m "feat(studio): information components (map, timeline, comparison, quote, ranking, captions)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Composition Episode và Short, fixture mẫu 1 phút

**Files:**
- Create: `studio/core/fallback-frame.tsx`, `studio/core/scene-track.tsx`, `studio/core/compositions/overlays.tsx`, `studio/core/compositions/Episode.tsx`, `studio/core/compositions/Short.tsx`
- Create: `studio/scripts/lib/wav.ts`, `studio/scripts/make-fixture.ts`, `studio/scripts/prepare-preview.ts`
- Create: `studio/fixtures/sample-1min/episode.json`, `studio/fixtures/sample-1min/thumbnail.json`; sinh ra (commit): `studio/fixtures/sample-1min/voice/words.json`; sinh ra (không commit): `voice/narration.wav`, `music/bed.wav`
- Modify: `studio/src/Root.tsx`
- Test: `studio/tests/wav.test.ts`, `studio/tests/fixture.test.ts`

**Interfaces:**
- Consumes: `planSequences`, `sliceScenes`, `sliceWords` (Task 2); `EpisodeSpec`, `EpisodeSpecSchema`, `WordsSchema` (Task 2); `getPack`, `StylePack` (Task 4); `LayoutProvider` (Task 4); `EpisodeContextProvider` (Task 7); `musicVolumeAt`, `secToFrames` (Task 1); `validateEpisode` (Task 4); `preparePublicDir`, `STUDIO_ROOT` (Task 3, 5).
- Produces:
  - `FallbackFrame({ children })`
  - `SceneTrack({ scenes, fps, pack, aspect, words })`, `SceneLayers({ scene, pack, aspect })`
  - `ChapterOverlay`, `CaptionsOverlay`, `HookOverlay`, `EpisodeAudio({ spec, words, startSeconds })`, `CHAPTER_SECONDS = 2.5`
  - `type EpisodeProps = { spec: EpisodeSpec; words: Word[] }`, `Episode`, `episodeMetadata`
  - `type ShortProps = { spec: EpisodeSpec; words: Word[]; range: [number, number]; hook?: string }`, `Short`, `shortMetadata`
  - `encodeWav(samples: Float32Array, sampleRate: number): Buffer`
  - `FIXTURE_DIR` (`scripts/make-fixture.ts`), `makeFixtureWords(): Word[]`

- [ ] **Step 1: Viết test thất bại cho wav và fixture**

`studio/tests/wav.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import { encodeWav } from '../scripts/lib/wav';

describe('encodeWav', () => {
  it('writes a 16-bit mono PCM header and clamps samples', () => {
    const buf = encodeWav(new Float32Array([0, 1, -2]), 44100);
    expect(buf.length).toBe(44 + 6);
    expect(buf.toString('ascii', 0, 4)).toBe('RIFF');
    expect(buf.toString('ascii', 8, 12)).toBe('WAVE');
    expect(buf.readUInt32LE(24)).toBe(44100);
    expect(buf.readUInt16LE(34)).toBe(16);
    expect(buf.readInt16LE(44 + 2)).toBe(32767);
    expect(buf.readInt16LE(44 + 4)).toBe(-32767);
  });
});
```

`studio/tests/fixture.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import flatVector from '../packs/styles/flat-vector';
import { EpisodeSpecSchema, WordsSchema } from '../core/schema/episode';
import { validateEpisode } from '../core/validate';
import spec from '../fixtures/sample-1min/episode.json';
import words from '../fixtures/sample-1min/voice/words.json';
import { makeFixtureWords } from '../scripts/make-fixture';

describe('sample-1min fixture', () => {
  it('is a valid 60s episode for flat-vector', () => {
    const parsed = EpisodeSpecSchema.parse(spec);
    expect(parsed.duration).toBe(60);
    expect(validateEpisode(parsed, flatVector)).toEqual([]);
  });

  it('uses every component except ChapterCard and Captions (added by the composition)', () => {
    const used = new Set(EpisodeSpecSchema.parse(spec).scenes.flatMap((s) => s.layers.map((l) => l.component)));
    for (const name of Object.keys(flatVector.components)) {
      if (name === 'ChapterCard' || name === 'Captions') continue;
      expect(used.has(name), name).toBe(true);
    }
  });

  it('has committed words matching the generator', () => {
    expect(WordsSchema.parse(words)).toEqual(makeFixtureWords());
    expect(words[words.length - 1].end).toBeLessThanOrEqual(60);
  });
});
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `npx vitest run tests/wav.test.ts tests/fixture.test.ts`
Expected: FAIL, thiếu module và file fixture.

- [ ] **Step 3: Viết wav.ts và make-fixture.ts**

`studio/scripts/lib/wav.ts`:

```ts
export function encodeWav(samples: Float32Array, sampleRate: number): Buffer {
  const n = samples.length;
  const buf = Buffer.alloc(44 + n * 2);
  buf.write('RIFF', 0, 'ascii');
  buf.writeUInt32LE(36 + n * 2, 4);
  buf.write('WAVE', 8, 'ascii');
  buf.write('fmt ', 12, 'ascii');
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20);
  buf.writeUInt16LE(1, 22);
  buf.writeUInt32LE(sampleRate, 24);
  buf.writeUInt32LE(sampleRate * 2, 28);
  buf.writeUInt16LE(2, 32);
  buf.writeUInt16LE(16, 34);
  buf.write('data', 36, 'ascii');
  buf.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    buf.writeInt16LE(Math.round(s * 32767), 44 + i * 2);
  }
  return buf;
}
```

`studio/scripts/make-fixture.ts`:

```ts
import fs from 'node:fs';
import path from 'node:path';
import type { Word } from '../core/timing';
import { STUDIO_ROOT } from './lib/paths';
import { encodeWav } from './lib/wav';

export const FIXTURE_DIR = path.join(STUDIO_ROOT, 'fixtures', 'sample-1min');
const RATE = 44100;
const DURATION = 60;

const SENTENCES = [
  'Every school bus in America is painted the same shade of yellow.',
  'That color has a name, and it has a history.',
  'In 1939 a meeting of educators agreed on one standard color.',
  'They called it National School Bus Chrome.',
  'It is easy to see in the early morning and late afternoon.',
  'Since then the rules around school buses have only grown.',
  'Drivers must stop when the red lights flash and the stop arm swings out.',
  'Some states hand out fines that can reach a thousand dollars.',
];

const r3 = (n: number) => Math.round(n * 1000) / 1000;

export function makeFixtureWords(): Word[] {
  const words: Word[] = [];
  let t = 0.3;
  for (let s = 0; ; s++) {
    for (const word of SENTENCES[s % SENTENCES.length].split(' ')) {
      const dur = 0.22 + 0.03 * Math.min(word.length, 8);
      if (t + dur > 59.6) return words;
      words.push({ word, start: r3(t), end: r3(t + dur) });
      t += dur + 0.06;
    }
    t += 0.45;
  }
}

function narration(): Float32Array {
  const out = new Float32Array(RATE * DURATION);
  let seed = 42;
  for (let i = 0; i < out.length; i++) {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    out[i] = ((seed / 0xffffffff) * 2 - 1) * 0.02;
  }
  return out;
}

function musicBed(): Float32Array {
  const seconds = 20;
  const out = new Float32Array(RATE * seconds);
  for (let i = 0; i < out.length; i++) {
    const t = i / RATE;
    out[i] = 0.05 * Math.sin(2 * Math.PI * 220 * t) + 0.03 * Math.sin(2 * Math.PI * 330 * t);
  }
  return out;
}

function main() {
  fs.mkdirSync(path.join(FIXTURE_DIR, 'voice'), { recursive: true });
  fs.mkdirSync(path.join(FIXTURE_DIR, 'music'), { recursive: true });
  fs.writeFileSync(path.join(FIXTURE_DIR, 'voice', 'narration.wav'), encodeWav(narration(), RATE));
  fs.writeFileSync(path.join(FIXTURE_DIR, 'music', 'bed.wav'), encodeWav(musicBed(), RATE));
  fs.writeFileSync(path.join(FIXTURE_DIR, 'voice', 'words.json'), JSON.stringify(makeFixtureWords(), null, 2) + '\n');
  console.log(`fixture written to ${path.relative(STUDIO_ROOT, FIXTURE_DIR)}`);
}

if (process.argv[1] && path.resolve(process.argv[1]).endsWith(path.join('scripts', 'make-fixture.ts'))) main();
```

- [ ] **Step 4: Viết fixture episode.json và thumbnail.json**

`studio/fixtures/sample-1min/episode.json` (nội dung mẫu, không phải dữ kiện đã kiểm chứng):

```json
{
  "version": 1,
  "style": "flat-vector",
  "fps": 30,
  "audio": { "narration": "voice/narration.wav", "words": "voice/words.json", "music": "music/bed.wav" },
  "chapters": [
    { "title": "The Yellow Giant", "start": 0 },
    { "title": "The Rules", "start": 25 }
  ],
  "captions": true,
  "duration": 60,
  "scenes": [
    { "id": "s1", "start": 0, "end": 6, "transition": "cut", "layers": [
      { "component": "TitleCard", "props": { "title": "Every School Bus Rule, Explained", "subtitle": "Why the yellow giant plays by its own rules" } }
    ] },
    { "id": "s2", "start": 6, "end": 13, "transition": "fade", "layers": [
      { "component": "BackdropSet", "props": { "scene": "street" } },
      { "component": "VehicleSet", "props": { "object": "bus", "motion": "drive-in", "size": 34 } },
      { "component": "CalloutArrow", "props": { "target": { "x": 50, "y": 62 }, "label": "Stop arm" } }
    ] },
    { "id": "s3", "start": 13, "end": 19, "transition": "slide", "layers": [
      { "component": "StatNumber", "props": { "value": 480000, "suffix": " buses", "caption": "School buses on US roads every school day" } }
    ] },
    { "id": "s4", "start": 19, "end": 25, "transition": "fade", "layers": [
      { "component": "USMap", "props": { "highlight": ["NY", "CA", "TX"], "labels": [{ "state": "TX", "text": "Strictest fines" }], "mode": "fill" } }
    ] },
    { "id": "s5", "start": 25, "end": 31, "transition": "cut", "layers": [
      { "component": "Timeline", "props": { "events": [
        { "year": "1939", "label": "National Chrome Yellow" },
        { "year": "1974", "label": "Federal safety standards" },
        { "year": "1977", "label": "Crash tests required" },
        { "year": "2024", "label": "Electric fleets" }
      ] } }
    ] },
    { "id": "s6", "start": 31, "end": 37, "transition": "fade", "layers": [
      { "component": "Comparison", "props": {
        "left": { "title": "School bus", "object": "bus", "points": ["Built like a tank", "Strict inspections"] },
        "right": { "title": "Family car", "object": "automobile", "points": ["Seatbelts", "Crumple zones"] }
      } }
    ] },
    { "id": "s7", "start": 37, "end": 42, "transition": "slide", "layers": [
      { "component": "BackdropSet", "props": { "scene": "rail" } },
      { "component": "PeopleSilhouettes", "props": { "count": 7, "arrangement": "row", "highlight": 3 } }
    ] },
    { "id": "s8", "start": 42, "end": 48, "transition": "fade", "layers": [
      { "component": "Quote", "props": { "text": "The safest way to get to school is on a school bus.", "source": "NHTSA" } }
    ] },
    { "id": "s9", "start": 48, "end": 54, "transition": "cut", "layers": [
      { "component": "RankList", "props": { "title": "Most common violations", "items": [
        { "rank": 1, "label": "Passing a stopped bus", "value": "41%" },
        { "rank": 2, "label": "Speeding in school zones", "value": "27%" },
        { "rank": 3, "label": "Ignoring crossing guards", "value": "12%" }
      ] } }
    ] },
    { "id": "s10", "start": 54, "end": 60, "transition": "fade", "layers": [
      { "component": "LabeledObjectScene", "props": { "items": [
        { "object": "school", "label": "School" },
        { "object": "bus", "label": "Bus" },
        { "object": "house", "label": "Home" }
      ] } }
    ] }
  ]
}
```

`studio/fixtures/sample-1min/thumbnail.json`:

```json
{ "headline": "Every Bus Rule", "object": "bus", "accent": "#F4B400" }
```

- [ ] **Step 5: Sinh fixture và chạy test**

```bash
npm run make-fixture && npx vitest run tests/wav.test.ts tests/fixture.test.ts
```

Expected: PASS.

- [ ] **Step 6: Viết fallback-frame.tsx và scene-track.tsx**

`studio/core/fallback-frame.tsx`:

```tsx
import React from 'react';
import { AbsoluteFill, useVideoConfig } from 'remotion';
import { LayoutProvider } from './layout-context';

const Box: React.FC<{ w: number; h: number; children: React.ReactNode }> = ({ w, h, children }) => (
  <div style={{ position: 'relative', width: w, height: h, overflow: 'hidden' }}>
    <LayoutProvider width={w} height={h}>
      {children}
    </LayoutProvider>
  </div>
);

/** Shows a 16:9-only layer inside a vertical frame: blurred enlarged copy behind, sharp copy centered. */
export const FallbackFrame: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { width, height } = useVideoConfig();
  const w = width;
  const h = Math.round((width * 9) / 16);
  const bgScale = (height / h) * 1.1;
  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <AbsoluteFill
        style={{ justifyContent: 'center', alignItems: 'center', filter: 'blur(28px) brightness(0.85)', transform: `scale(${bgScale})` }}
      >
        <Box w={w} h={h}>{children}</Box>
      </AbsoluteFill>
      <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center' }}>
        <Box w={w} h={h}>{children}</Box>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
```

`studio/core/scene-track.tsx`:

```tsx
import React, { useMemo } from 'react';
import { AbsoluteFill } from 'remotion';
import { TransitionSeries, linearTiming } from '@remotion/transitions';
import { fade } from '@remotion/transitions/fade';
import { slide } from '@remotion/transitions/slide';
import { EpisodeContextProvider } from './episode-context';
import { FallbackFrame } from './fallback-frame';
import type { Aspect } from './layout';
import type { StylePack } from './pack';
import type { Layer, Scene } from './schema/episode';
import { planSequences } from './sequences';
import type { Word } from './timing';

const LayerView: React.FC<{ layer: Layer; pack: StylePack; aspect: Aspect }> = ({ layer, pack, aspect }) => {
  const c = pack.components[layer.component];
  if (!c) throw new Error(`Unknown component: ${layer.component}`);
  const props = useMemo(() => c.schema.parse(layer.props), [c, layer.props]);
  const el = (
    <AbsoluteFill>
      <c.Component {...props} />
    </AbsoluteFill>
  );
  return c.meta.aspects.includes(aspect) ? el : <FallbackFrame>{el}</FallbackFrame>;
};

export const SceneLayers: React.FC<{ scene: Scene; pack: StylePack; aspect: Aspect }> = ({ scene, pack, aspect }) => (
  <AbsoluteFill style={{ backgroundColor: pack.tokens.colors.background }}>
    {scene.layers.map((layer, i) => (
      <LayerView key={i} layer={layer} pack={pack} aspect={aspect} />
    ))}
  </AbsoluteFill>
);

export const SceneTrack: React.FC<{ scenes: Scene[]; fps: number; pack: StylePack; aspect: Aspect; words: Word[] }> = ({
  scenes,
  fps,
  pack,
  aspect,
  words,
}) => {
  const plans = useMemo(() => planSequences(scenes, fps, pack.tokens.motion.transitionFrames), [scenes, fps, pack]);
  return (
    <TransitionSeries>
      {plans.flatMap((p, i) => {
        const items: React.ReactNode[] = [];
        if (p.transitionIn) {
          items.push(
            <TransitionSeries.Transition
              key={`t-${i}`}
              presentation={p.transitionIn.kind === 'fade' ? fade() : slide({ direction: 'from-right' })}
              timing={linearTiming({ durationInFrames: p.transitionIn.frames })}
            />,
          );
        }
        items.push(
          <TransitionSeries.Sequence key={`s-${p.scene.id}`} durationInFrames={p.durationInFrames}>
            <EpisodeContextProvider value={{ words, sceneStartFrame: p.from }}>
              <SceneLayers scene={p.scene} pack={pack} aspect={aspect} />
            </EpisodeContextProvider>
          </TransitionSeries.Sequence>,
        );
        return items;
      })}
    </TransitionSeries>
  );
};
```

- [ ] **Step 7: Viết overlays.tsx, Episode.tsx, Short.tsx**

`studio/core/compositions/overlays.tsx`:

```tsx
import React from 'react';
import { AbsoluteFill, Audio, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import type { StylePack } from '../pack';
import type { EpisodeSpec } from '../schema/episode';
import { musicVolumeAt, secToFrames, type Word } from '../timing';

export const CHAPTER_SECONDS = 2.5;
const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

export const ChapterOverlay: React.FC<{ pack: StylePack; number: number; title: string }> = ({ pack, number, title }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const card = pack.components.ChapterCard;
  if (!card) return null;
  const dur = Math.round(CHAPTER_SECONDS * fps);
  const props = card.schema.parse({ number, title, variant: 'banner' });
  return (
    <AbsoluteFill style={{ opacity: interpolate(frame, [dur - 10, dur], [1, 0], clamp) }}>
      <card.Component {...props} />
    </AbsoluteFill>
  );
};

export const CaptionsOverlay: React.FC<{ pack: StylePack }> = ({ pack }) => {
  const cap = pack.components.Captions;
  if (!cap) return null;
  const props = cap.schema.parse({ style: 'bar' });
  return (
    <AbsoluteFill>
      <cap.Component {...props} />
    </AbsoluteFill>
  );
};

export const HookOverlay: React.FC<{ pack: StylePack; text: string }> = ({ pack, text }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const title = pack.components.TitleCard;
  if (!title) return null;
  const props = title.schema.parse({ title: text });
  const end = 2 * fps;
  return (
    <AbsoluteFill style={{ backgroundColor: 'rgba(255,255,255,0.82)', opacity: interpolate(frame, [end - 10, end], [1, 0], clamp) }}>
      <title.Component {...props} />
    </AbsoluteFill>
  );
};

export const EpisodeAudio: React.FC<{ spec: EpisodeSpec; words: Word[]; startSeconds: number }> = ({
  spec,
  words,
  startSeconds,
}) => {
  const { fps } = useVideoConfig();
  const startFrom = secToFrames(startSeconds, fps);
  return (
    <>
      <Audio src={staticFile(`episode/${spec.audio.narration}`)} startFrom={startFrom} />
      {spec.audio.music ? (
        <Audio
          src={staticFile(`episode/${spec.audio.music}`)}
          loop
          startFrom={startFrom}
          volume={(f) => musicVolumeAt(f / fps, words)}
        />
      ) : null}
    </>
  );
};
```

Lưu ý: với nhạc nền `loop` và `startFrom`, nếu phiên bản Remotion báo lỗi kết hợp hai prop này thì bỏ `startFrom` cho nhạc nền (nhạc là vòng lặp, lệch điểm bắt đầu không quan trọng) và ghi trong báo cáo.

`studio/core/compositions/Episode.tsx`:

```tsx
import React from 'react';
import { AbsoluteFill, Sequence, useVideoConfig, type CalculateMetadataFunction } from 'remotion';
import { EpisodeContextProvider } from '../episode-context';
import { getPack } from '../packs';
import { SceneTrack } from '../scene-track';
import type { EpisodeSpec } from '../schema/episode';
import { secToFrames, type Word } from '../timing';
import { CHAPTER_SECONDS, CaptionsOverlay, ChapterOverlay, EpisodeAudio } from './overlays';

export type EpisodeProps = { spec: EpisodeSpec; words: Word[] };

export const Episode: React.FC<EpisodeProps> = ({ spec, words }) => {
  const pack = getPack(spec.style);
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ backgroundColor: pack.tokens.colors.background }}>
      <SceneTrack scenes={spec.scenes} fps={fps} pack={pack} aspect="16:9" words={words} />
      {spec.chapters.map((c, i) => (
        <Sequence key={i} from={secToFrames(c.start, fps)} durationInFrames={Math.round(CHAPTER_SECONDS * fps)}>
          <ChapterOverlay pack={pack} number={i + 1} title={c.title} />
        </Sequence>
      ))}
      {spec.captions ? (
        <EpisodeContextProvider value={{ words, sceneStartFrame: 0 }}>
          <CaptionsOverlay pack={pack} />
        </EpisodeContextProvider>
      ) : null}
      <EpisodeAudio spec={spec} words={words} startSeconds={0} />
    </AbsoluteFill>
  );
};

export const episodeMetadata: CalculateMetadataFunction<EpisodeProps> = ({ props }) => ({
  durationInFrames: secToFrames(props.spec.duration, props.spec.fps),
  fps: props.spec.fps,
  width: 1920,
  height: 1080,
});
```

`studio/core/compositions/Short.tsx`:

```tsx
import React, { useMemo } from 'react';
import { AbsoluteFill, Sequence, useVideoConfig, type CalculateMetadataFunction } from 'remotion';
import { EpisodeContextProvider } from '../episode-context';
import { getPack } from '../packs';
import { SceneTrack } from '../scene-track';
import type { EpisodeSpec } from '../schema/episode';
import { sliceScenes, sliceWords } from '../sequences';
import { secToFrames, type Word } from '../timing';
import { CaptionsOverlay, EpisodeAudio, HookOverlay } from './overlays';

export type ShortProps = { spec: EpisodeSpec; words: Word[]; range: [number, number]; hook?: string };

export const Short: React.FC<ShortProps> = ({ spec, words, range, hook }) => {
  const pack = getPack(spec.style);
  const { fps } = useVideoConfig();
  const [start, end] = range;
  const scenes = useMemo(() => sliceScenes(spec.scenes, start, end), [spec, start, end]);
  const local = useMemo(() => sliceWords(words, start, end), [words, start, end]);
  return (
    <AbsoluteFill style={{ backgroundColor: pack.tokens.colors.background }}>
      <SceneTrack scenes={scenes} fps={fps} pack={pack} aspect="9:16" words={local} />
      {spec.captions ? (
        <EpisodeContextProvider value={{ words: local, sceneStartFrame: 0 }}>
          <CaptionsOverlay pack={pack} />
        </EpisodeContextProvider>
      ) : null}
      {hook ? (
        <Sequence durationInFrames={2 * fps}>
          <HookOverlay pack={pack} text={hook} />
        </Sequence>
      ) : null}
      <EpisodeAudio spec={spec} words={local} startSeconds={start} />
    </AbsoluteFill>
  );
};

export const shortMetadata: CalculateMetadataFunction<ShortProps> = ({ props }) => ({
  durationInFrames: secToFrames(props.range[1] - props.range[0], props.spec.fps),
  fps: props.spec.fps,
  width: 1080,
  height: 1920,
});
```

- [ ] **Step 8: Đăng ký Episode và Short trong Root; viết prepare-preview**

`studio/src/Root.tsx`:

```tsx
import React from 'react';
import { Composition } from 'remotion';
import { ComponentPreview, previewMetadata, type PreviewProps } from '../core/compositions/ComponentPreview';
import { Episode, episodeMetadata } from '../core/compositions/Episode';
import { Short, shortMetadata } from '../core/compositions/Short';
import { EpisodeSpecSchema, WordsSchema } from '../core/schema/episode';
import fixtureSpec from '../fixtures/sample-1min/episode.json';
import fixtureWords from '../fixtures/sample-1min/voice/words.json';
import { loadPackFonts } from '../packs/styles/flat-vector/fonts';

loadPackFonts();

const spec = EpisodeSpecSchema.parse(fixtureSpec);
const words = WordsSchema.parse(fixtureWords);

const previewDefaults: PreviewProps = {
  style: 'flat-vector',
  component: 'TitleCard',
  props: { title: 'Every Rule Explained' },
  aspect: '16:9',
};

export const Root: React.FC = () => (
  <>
    <Composition
      id="ComponentPreview"
      component={ComponentPreview}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={150}
      defaultProps={previewDefaults}
      calculateMetadata={previewMetadata}
    />
    <Composition
      id="Episode"
      component={Episode}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={1800}
      defaultProps={{ spec, words }}
      calculateMetadata={episodeMetadata}
    />
    <Composition
      id="Short"
      component={Short}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={900}
      defaultProps={{ spec, words, range: [6, 37] as [number, number], hook: 'Why are school buses yellow?' }}
      calculateMetadata={shortMetadata}
    />
  </>
);
```

`studio/scripts/prepare-preview.ts` (cho `npm run studio`: chép tài nguyên pack và media fixture vào `out/public`, đúng thư mục `remotion.config.ts` trỏ tới):

```ts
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
```

- [ ] **Step 9: Kiểm tra bằng typecheck, test và render khung tĩnh**

```bash
npx vitest run && npm run typecheck
npx tsx scripts/prepare-preview.ts
npx remotion still src/index.ts Episode out/episode-f240.png --frame=240
npx remotion still src/index.ts Short out/short-f30.png --frame=30
npx remotion still src/index.ts Short out/short-f300.png --frame=300
```

Expected: test PASS; ba PNG được tạo. Mở PNG: `episode-f240` (giây 8) là cảnh đường phố có xe buýt, mũi tên và phụ đề; `short-f30` là khung dọc có hook; `short-f300` (giây 16 của episode) là cảnh StatNumber ở bố cục dọc. Nếu ảnh sai, sửa trước khi commit.

- [ ] **Step 10: Commit**

```bash
cd .. && git add studio/core studio/src studio/scripts studio/fixtures studio/tests
git commit -m "feat(studio): Episode and Short compositions with transitions, chapters, captions, ducked music

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Thumbnail và ContactSheet

**Files:**
- Modify: `studio/core/pack.ts`, `studio/packs/styles/flat-vector/index.ts`, `studio/src/Root.tsx`, `studio/tests/validate.test.ts`
- Create: `studio/packs/styles/flat-vector/thumbnail.tsx`, `studio/core/compositions/Thumbnail.tsx`, `studio/core/compositions/ContactSheet.tsx`
- Test: `studio/tests/thumbnail.test.ts`

**Interfaces:**
- Consumes: `SceneLayers` (Task 8), `LayoutProvider` (Task 4), `EpisodeContextProvider` (Task 7), `secToFrames` (Task 1), `getPack` (Task 4), `objectSchema`, `hexColor`, `FitText`, `FluentObject` (Task 4).
- Produces:
  - `type StyleThumbnail = { schema: z.ZodTypeAny; Component: React.FC<any> }`; trường mới `StylePack.thumbnail: StyleThumbnail`
  - `type ThumbnailProps = { style: string; props: Record<string, unknown> }`, `Thumbnail`
  - `type ContactSheetProps = { spec: EpisodeSpec; words: Word[] }`, `ContactSheet`, `contactSheetMetadata`, `CONTACT = { cols: 4, cellW: 480, cellH: 270, labelH: 36 }`

- [ ] **Step 1: Viết test thất bại**

`studio/tests/thumbnail.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import flatVector from '../packs/styles/flat-vector';
import thumb from '../fixtures/sample-1min/thumbnail.json';
import { CONTACT, contactSheetHeight } from '../core/compositions/ContactSheet';

describe('flat-vector thumbnail', () => {
  it('accepts the fixture thumbnail props and fills the default accent', () => {
    const parsed = flatVector.thumbnail.schema.parse({ headline: 'Every Bus Rule', object: 'bus' });
    expect(parsed.accent).toMatch(/^#/);
    expect(flatVector.thumbnail.schema.safeParse(thumb).success).toBe(true);
  });

  it('rejects unknown objects and long headlines', () => {
    expect(flatVector.thumbnail.schema.safeParse({ headline: 'x', object: 'not-a-thing' }).success).toBe(false);
    expect(flatVector.thumbnail.schema.safeParse({ headline: 'x'.repeat(41), object: 'bus' }).success).toBe(false);
  });
});

describe('contactSheetHeight', () => {
  it('uses one row per four scenes', () => {
    expect(contactSheetHeight(1)).toBe(CONTACT.cellH + CONTACT.labelH);
    expect(contactSheetHeight(10)).toBe(3 * (CONTACT.cellH + CONTACT.labelH));
  });
});
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `npx vitest run tests/thumbnail.test.ts`
Expected: FAIL (`flatVector.thumbnail` chưa có, thiếu module ContactSheet).

- [ ] **Step 3: Mở rộng type pack và viết thumbnail của pack**

Trong `studio/core/pack.ts`, thêm type và trường:

```ts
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
```

Trong `studio/tests/validate.test.ts`, pack giả cần trường mới; thêm vào object `pack`:

```ts
  thumbnail: { schema: z.object({}), Component: () => null },
```

`studio/packs/styles/flat-vector/thumbnail.tsx`:

```tsx
import React from 'react';
import { z } from 'zod';
import { AbsoluteFill } from 'remotion';
import type { StyleThumbnail } from '../../../core/pack';
import { tokens } from './tokens';
import { FitText, FluentObject, hexColor, objectSchema } from './ui';

const schema = z.object({
  headline: z.string().min(1).max(40),
  object: objectSchema,
  accent: hexColor.default('#F4B400'),
});
type Props = z.infer<typeof schema>;

/** Splits the headline into two lines of similar length. */
const twoLines = (text: string): string[] => {
  const words = text.split(/\s+/);
  if (words.length < 2) return [text];
  let best = 1;
  let bestDiff = Infinity;
  for (let i = 1; i < words.length; i++) {
    const diff = Math.abs(words.slice(0, i).join(' ').length - words.slice(i).join(' ').length);
    if (diff < bestDiff) {
      best = i;
      bestDiff = diff;
    }
  }
  return [words.slice(0, best).join(' '), words.slice(best).join(' ')];
};

const ThumbnailComponent: React.FC<Props> = ({ headline, object, accent }) => {
  const W = 1280;
  const H = 720;
  return (
    <AbsoluteFill style={{ backgroundColor: accent }}>
      <div style={{ position: 'absolute', left: 0, bottom: 0, width: W, height: 26, background: tokens.colors.ink }} />
      <div
        style={{
          position: 'absolute',
          left: 56,
          top: 0,
          height: H,
          width: W * 0.56,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'flex-start',
          gap: 8,
        }}
      >
        {twoLines(headline.toUpperCase()).map((line, i) => (
          <FitText
            key={i}
            text={line}
            maxWidth={W * 0.56}
            maxSize={170}
            weight={900}
            color={tokens.colors.ink}
            style={{ textAlign: 'left', WebkitTextStroke: `3px ${tokens.colors.white}` }}
          />
        ))}
      </div>
      <div
        style={{
          position: 'absolute',
          right: 60,
          top: H * 0.14,
          width: H * 0.72,
          height: H * 0.72,
          borderRadius: '50%',
          background: tokens.colors.white,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          transform: 'rotate(-6deg)',
          boxShadow: `14px 14px 0 ${tokens.colors.ink}`,
        }}
      >
        <FluentObject slug={object} size={H * 0.52} />
      </div>
    </AbsoluteFill>
  );
};

export const thumbnail: StyleThumbnail = { schema, Component: ThumbnailComponent };
```

Trong `studio/packs/styles/flat-vector/index.ts`, thêm `import { thumbnail } from './thumbnail';` và trường `thumbnail,` vào object `flatVector`.

- [ ] **Step 4: Viết composition Thumbnail và ContactSheet**

`studio/core/compositions/Thumbnail.tsx`:

```tsx
import React, { useMemo } from 'react';
import { getPack } from '../packs';

export type ThumbnailProps = { style: string; props: Record<string, unknown> };

export const Thumbnail: React.FC<ThumbnailProps> = ({ style, props }) => {
  const { thumbnail } = getPack(style);
  const parsed = useMemo(() => thumbnail.schema.parse(props), [thumbnail, props]);
  return <thumbnail.Component {...parsed} />;
};
```

`studio/core/compositions/ContactSheet.tsx`:

```tsx
import React from 'react';
import { AbsoluteFill, Freeze, type CalculateMetadataFunction } from 'remotion';
import { EpisodeContextProvider } from '../episode-context';
import { LayoutProvider } from '../layout-context';
import { getPack } from '../packs';
import { SceneLayers } from '../scene-track';
import type { EpisodeSpec } from '../schema/episode';
import { secToFrames, type Word } from '../timing';

export const CONTACT = { cols: 4, cellW: 480, cellH: 270, labelH: 36 } as const;

export type ContactSheetProps = { spec: EpisodeSpec; words: Word[] };

export const contactSheetHeight = (scenes: number) =>
  Math.ceil(scenes / CONTACT.cols) * (CONTACT.cellH + CONTACT.labelH);

const fmt = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;

export const ContactSheet: React.FC<ContactSheetProps> = ({ spec, words }) => {
  const pack = getPack(spec.style);
  const scale = CONTACT.cellW / 1920;
  return (
    <AbsoluteFill style={{ backgroundColor: '#222226' }}>
      {spec.scenes.map((scene, i) => {
        const from = secToFrames(scene.start, spec.fps);
        const mid = Math.floor((secToFrames(scene.end, spec.fps) - from) / 2);
        const x = (i % CONTACT.cols) * CONTACT.cellW;
        const y = Math.floor(i / CONTACT.cols) * (CONTACT.cellH + CONTACT.labelH);
        return (
          <div key={scene.id} style={{ position: 'absolute', left: x, top: y, width: CONTACT.cellW }}>
            <div style={{ position: 'relative', width: CONTACT.cellW, height: CONTACT.cellH, overflow: 'hidden' }}>
              <div style={{ position: 'absolute', width: 1920, height: 1080, transform: `scale(${scale})`, transformOrigin: 'top left' }}>
                <LayoutProvider width={1920} height={1080}>
                  <Freeze frame={mid}>
                    <EpisodeContextProvider value={{ words, sceneStartFrame: from }}>
                      <SceneLayers scene={scene} pack={pack} aspect="16:9" />
                    </EpisodeContextProvider>
                  </Freeze>
                </LayoutProvider>
              </div>
            </div>
            <div style={{ height: CONTACT.labelH, color: '#fff', fontFamily: 'Inter', fontSize: 18, lineHeight: `${CONTACT.labelH}px`, paddingLeft: 8 }}>
              {scene.id} · {fmt(scene.start)}–{fmt(scene.end)} · {scene.layers.map((l) => l.component).join(' + ')}
            </div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

export const contactSheetMetadata: CalculateMetadataFunction<ContactSheetProps> = ({ props }) => ({
  width: CONTACT.cols * CONTACT.cellW,
  height: contactSheetHeight(props.spec.scenes.length),
});
```

- [ ] **Step 5: Đăng ký Still trong Root**

Trong `studio/src/Root.tsx`: thêm import

```tsx
import { Still } from 'remotion';
import { ContactSheet, contactSheetMetadata } from '../core/compositions/ContactSheet';
import { Thumbnail } from '../core/compositions/Thumbnail';
import fixtureThumb from '../fixtures/sample-1min/thumbnail.json';
```

(gộp `Still` vào dòng import `Composition` sẵn có), và thêm vào cuối fragment:

```tsx
    <Still
      id="Thumbnail"
      component={Thumbnail}
      width={1280}
      height={720}
      defaultProps={{ style: 'flat-vector', props: fixtureThumb as Record<string, unknown> }}
    />
    <Still
      id="ContactSheet"
      component={ContactSheet}
      width={1920}
      height={1080}
      defaultProps={{ spec, words }}
      calculateMetadata={contactSheetMetadata}
    />
```

- [ ] **Step 6: Test, typecheck, render thử hai still**

```bash
npx vitest run && npm run typecheck && npm run check-registry
npx tsx scripts/prepare-preview.ts
npx remotion still src/index.ts Thumbnail out/thumbnail.png
npx remotion still src/index.ts ContactSheet out/contact-sheet.png
```

Expected: test PASS; `out/thumbnail.png` 1280×720 có chữ to và xe buýt trong vòng tròn; `out/contact-sheet.png` 1920×918 (3 hàng) có 10 ô cảnh kèm nhãn.

- [ ] **Step 7: Commit**

```bash
cd .. && git add studio/core studio/packs studio/src studio/tests
git commit -m "feat(studio): thumbnail template and contact sheet still

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Lệnh render và kiểm tra bằng ffprobe

**Files:**
- Create: `studio/scripts/lib/args.ts`, `studio/scripts/lib/ffprobe.ts`, `studio/scripts/render.ts`
- Test: `studio/tests/args.test.ts`, `studio/tests/ffprobe.test.ts`

**Interfaces:**
- Consumes: `EpisodeSpecSchema`, `WordsSchema` (Task 2); `getPack`, `validateEpisode` (Task 4); `preparePublicDir`, `bundleStudio` (Task 5); `STUDIO_ROOT` (Task 3).
- Produces:
  - `type RenderArgs = { episode: string; short?: [number, number]; hook?: string; thumbnail?: string; contactSheet: boolean; out?: string; concurrency?: number }`, `parseRenderArgs(argv: string[]): RenderArgs`
  - `type ProbeResult = { duration: number; width?: number; height?: number }`, `parseProbeJson(json: string): ProbeResult`, `probe(file: string): ProbeResult`
  - `type RenderResult = { output: string; bundleSeconds: number; renderSeconds: number }`, `runRender(args: RenderArgs, log?: (msg: string) => void): Promise<RenderResult>`

- [ ] **Step 1: Viết test thất bại**

`studio/tests/args.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import { parseRenderArgs } from '../scripts/lib/args';

describe('parseRenderArgs', () => {
  it('parses a long render', () => {
    expect(parseRenderArgs(['ep/episode.json'])).toEqual({ episode: 'ep/episode.json', contactSheet: false });
  });

  it('parses a short with hook, output and concurrency', () => {
    expect(parseRenderArgs(['e.json', '--short', '6-37.5', '--hook', 'Why yellow?', '--out', 'x.mp4', '--concurrency', '4'])).toEqual({
      episode: 'e.json',
      short: [6, 37.5],
      hook: 'Why yellow?',
      out: 'x.mp4',
      concurrency: 4,
      contactSheet: false,
    });
  });

  it('parses thumbnail and contact sheet modes', () => {
    expect(parseRenderArgs(['e.json', '--thumbnail', 't.json']).thumbnail).toBe('t.json');
    expect(parseRenderArgs(['e.json', '--contact-sheet']).contactSheet).toBe(true);
  });

  it('rejects bad input', () => {
    expect(() => parseRenderArgs([])).toThrow(/usage/);
    expect(() => parseRenderArgs(['e.json', '--short', 'abc'])).toThrow(/--short/);
    expect(() => parseRenderArgs(['e.json', '--short', '10-5'])).toThrow(/--short/);
    expect(() => parseRenderArgs(['e.json', '--concurrency', '0'])).toThrow(/--concurrency/);
    expect(() => parseRenderArgs(['e.json', '--short', '1-5', '--thumbnail', 't.json'])).toThrow(/only one/);
    expect(() => parseRenderArgs(['e.json', '--bogus'])).toThrow(/unknown option/);
  });
});
```

`studio/tests/ffprobe.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import { parseProbeJson } from '../scripts/lib/ffprobe';

describe('parseProbeJson', () => {
  it('reads duration and the first video stream size', () => {
    const json = JSON.stringify({
      streams: [{ width: 1920, height: 1080 }, {}],
      format: { duration: '60.032000' },
    });
    expect(parseProbeJson(json)).toEqual({ duration: 60.032, width: 1920, height: 1080 });
  });

  it('handles audio-only files', () => {
    expect(parseProbeJson(JSON.stringify({ streams: [{}], format: { duration: '59.5' } }))).toEqual({ duration: 59.5 });
  });

  it('fails without a duration', () => {
    expect(() => parseProbeJson('{"format":{}}')).toThrow(/duration/);
  });
});
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `npx vitest run tests/args.test.ts tests/ffprobe.test.ts`
Expected: FAIL, thiếu module.

- [ ] **Step 3: Viết args.ts và ffprobe.ts**

`studio/scripts/lib/args.ts`:

```ts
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
```

`studio/scripts/lib/ffprobe.ts`:

```ts
import { spawnSync } from 'node:child_process';
import { STUDIO_ROOT } from './paths';

export type ProbeResult = { duration: number; width?: number; height?: number };

export function parseProbeJson(json: string): ProbeResult {
  const data = JSON.parse(json) as {
    streams?: { width?: number; height?: number }[];
    format?: { duration?: string };
  };
  const duration = Number(data.format?.duration);
  if (!Number.isFinite(duration)) throw new Error('ffprobe output has no duration');
  const video = data.streams?.find((s) => s.width && s.height);
  return video ? { duration, width: video.width, height: video.height } : { duration };
}

export function probe(file: string): ProbeResult {
  const r = spawnSync(
    'npx',
    ['remotion', 'ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=width,height', '-of', 'json', `"${file}"`],
    { cwd: STUDIO_ROOT, encoding: 'utf8', shell: true },
  );
  if (r.status !== 0) throw new Error(`ffprobe failed for ${file}: ${r.stderr}`);
  return parseProbeJson(r.stdout);
}
```

- [ ] **Step 4: Chạy test args và ffprobe**

Run: `npx vitest run tests/args.test.ts tests/ffprobe.test.ts`
Expected: PASS.

- [ ] **Step 5: Viết render.ts**

`studio/scripts/render.ts`:

```ts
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
```

- [ ] **Step 6: Render thật bốn đầu ra từ fixture**

```bash
npm run make-fixture
npm run render -- fixtures/sample-1min/episode.json
npm run render -- fixtures/sample-1min/episode.json --short 6-37 --hook "Why are school buses yellow?"
npm run render -- fixtures/sample-1min/episode.json --thumbnail fixtures/sample-1min/thumbnail.json
npm run render -- fixtures/sample-1min/episode.json --contact-sheet
```

Expected: mỗi lệnh in `OK: ...`. Có `fixtures/sample-1min/renders/long.mp4` (60 giây, 1920×1080), `shorts/short_6-37.mp4` (31 giây, 1080×1920), `thumbnail.png`, `contact-sheet.png`. Xem nhanh video: chuyển cảnh mượt, banner chương ở 0:00 và 0:25, phụ đề chạy, nghe được nhạc nền nhỏ đi khi có "giọng" (tiếng ồn). Kiểm tra lỗi: `npm run render -- fixtures/sample-1min/episode.json --short 50-70` phải thoát mã 1 với thông báo episode chỉ dài 60s.

- [ ] **Step 7: Chạy toàn bộ test và commit**

```bash
npx vitest run && npm run typecheck
cd .. && git status --short   # chắc chắn không có mp4/png của fixture bị đưa vào
git add studio/scripts studio/tests
git commit -m "feat(studio): render CLI for episode, short, thumbnail and contact sheet with ffprobe checks

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Đo tốc độ render, README, nghiệm thu

**Files:**
- Create: `studio/scripts/bench.ts`, `studio/README.md`, `docs/superpowers/notes/2026-12-09-render-benchmark.md` (sinh bởi bench)
- Test: `studio/tests/bench.test.ts`

**Interfaces:**
- Consumes: `runRender`, `RenderResult` (Task 10); `FIXTURE_DIR` (Task 8); `REPO_ROOT`, `STUDIO_ROOT` (Task 3).
- Produces: `type BenchRow = { concurrency: number; bundleSeconds: number; renderSeconds: number }`, `estimateHours(row: BenchRow, videoMinutes: number, sampleMinutes: number): number`, `benchReport(rows: BenchRow[], machine: string, date: string): string`, `REMOTE_THRESHOLD_HOURS = 4`.

- [ ] **Step 1: Viết test thất bại**

`studio/tests/bench.test.ts`:

```ts
import { describe, expect, it } from 'vitest';
import { REMOTE_THRESHOLD_HOURS, benchReport, estimateHours } from '../scripts/bench';

describe('estimateHours', () => {
  it('scales render time linearly and adds one bundle', () => {
    expect(estimateHours({ concurrency: 4, bundleSeconds: 36, renderSeconds: 360 }, 20, 1)).toBeCloseTo(2.01, 2);
  });
});

describe('benchReport', () => {
  const rows = [
    { concurrency: 2, bundleSeconds: 30, renderSeconds: 900 },
    { concurrency: 4, bundleSeconds: 30, renderSeconds: 600 },
  ];

  it('picks the fastest setting and concludes local rendering is fine under the threshold', () => {
    const text = benchReport(rows, 'Test CPU x8', '2026-12-09');
    expect(text).toMatch(/\| 4 \|/);
    expect(text).toMatch(/Nhanh nhất: concurrency 4/);
    expect(text).toMatch(/render trên laptop được/);
  });

  it('recommends remote rendering above the threshold', () => {
    const slow = [{ concurrency: 4, bundleSeconds: 30, renderSeconds: (REMOTE_THRESHOLD_HOURS * 3600) / 20 + 60 }];
    expect(benchReport(slow, 'Slow CPU', '2026-12-09')).toMatch(/nên chuyển sang render từ xa/);
  });
});
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `npx vitest run tests/bench.test.ts`
Expected: FAIL, thiếu module.

- [ ] **Step 3: Viết bench.ts**

```ts
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { REPO_ROOT, STUDIO_ROOT } from './lib/paths';
import { FIXTURE_DIR } from './make-fixture';
import { runRender } from './render';

export type BenchRow = { concurrency: number; bundleSeconds: number; renderSeconds: number };

export const REMOTE_THRESHOLD_HOURS = 4;
const SAMPLE_MINUTES = 1;
const TARGET_MINUTES = 20;

export function estimateHours(row: BenchRow, videoMinutes: number, sampleMinutes: number): number {
  return (row.bundleSeconds + row.renderSeconds * (videoMinutes / sampleMinutes)) / 3600;
}

export function benchReport(rows: BenchRow[], machine: string, date: string): string {
  const best = [...rows].sort((a, b) => a.renderSeconds - b.renderSeconds)[0];
  const hours = estimateHours(best, TARGET_MINUTES, SAMPLE_MINUTES);
  const frames = SAMPLE_MINUTES * 60 * 30;
  const table = rows
    .map(
      (r) =>
        `| ${r.concurrency} | ${r.bundleSeconds.toFixed(1)} | ${r.renderSeconds.toFixed(1)} | ${(frames / r.renderSeconds).toFixed(2)} | ${estimateHours(r, TARGET_MINUTES, SAMPLE_MINUTES).toFixed(2)} |`,
    )
    .join('\n');
  const verdict =
    hours > REMOTE_THRESHOLD_HOURS
      ? `Ước tính ${hours.toFixed(1)} giờ cho video ${TARGET_MINUTES} phút, vượt ngưỡng ${REMOTE_THRESHOLD_HOURS} giờ: nên chuyển sang render từ xa.`
      : `Ước tính ${hours.toFixed(1)} giờ cho video ${TARGET_MINUTES} phút, dưới ngưỡng ${REMOTE_THRESHOLD_HOURS} giờ: render trên laptop được.`;
  return `# Đo tốc độ render (${date})

Máy: ${machine}. Mẫu: \`studio/fixtures/sample-1min\` (60 giây, 1920×1080, 30 fps, H.264 CRF 20).

| concurrency | bundle (giây) | render (giây) | khung/giây | ước tính 20 phút (giờ) |
|---|---|---|---|---|
${table}

Nhanh nhất: concurrency ${best.concurrency}.

**Kết luận:** ${verdict}

Ghi chú: ước tính nhân tuyến tính thời gian render của 1 phút; cảnh nặng hơn (nhiều lớp, bản đồ) có thể chậm hơn.
`;
}

async function main() {
  const episode = path.join(FIXTURE_DIR, 'episode.json');
  const rows: BenchRow[] = [];
  for (const concurrency of [2, 4, 6]) {
    console.log(`concurrency ${concurrency}...`);
    const out = path.join(STUDIO_ROOT, 'out', 'bench', `long-c${concurrency}.mp4`);
    const r = await runRender({ episode, concurrency, out, contactSheet: false }, () => undefined);
    rows.push({ concurrency, bundleSeconds: r.bundleSeconds, renderSeconds: r.renderSeconds });
    console.log(`  render ${r.renderSeconds.toFixed(1)}s`);
  }
  const cpus = os.cpus();
  const machine = `${cpus[0]?.model ?? 'unknown CPU'} (${cpus.length} luồng), ${(os.totalmem() / 2 ** 30).toFixed(0)} GB RAM, ${os.platform()}`;
  const file = path.join(REPO_ROOT, 'docs', 'superpowers', 'notes', '2026-12-09-render-benchmark.md');
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, benchReport(rows, machine, new Date().toISOString().slice(0, 10)));
  console.log(`wrote ${path.relative(REPO_ROOT, file)}`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((e) => {
    console.error(e);
    process.exit(1);
  });
}
```

Lưu ý test `estimateHours`: (36 + 360 × 20) / 3600 = 2,01.

- [ ] **Step 4: Chạy test bench**

Run: `npx vitest run tests/bench.test.ts`
Expected: PASS.

- [ ] **Step 5: Chạy bench thật (chạy nền, có thể mất 10–30 phút)**

```bash
npm run make-fixture && npm run bench
```

Expected: in thời gian từng mức concurrency, ghi `docs/superpowers/notes/2026-12-09-render-benchmark.md`. Đọc file và đưa kết luận vào báo cáo task.

- [ ] **Step 6: Viết studio/README.md**

````markdown
# Studio (Remotion)

Dựng video từ `episode.json`: composition `Episode` (16:9), `Short` (9:16), still `Thumbnail` và `ContactSheet`, cùng Style Pack `flat-vector` (14 component). Thiết kế: `docs/superpowers/specs/2026-12-09-remotion-studio-design.md`.

## Cài đặt

```bash
cd studio
npm install
npm run make-fixture   # sinh audio giả cho fixture mẫu 1 phút
```

## Lệnh thường dùng

| Lệnh | Việc |
|---|---|
| `npm test` | test vitest (schema, thời gian, cắt Short, phụ đề, registry, pixel) |
| `npm run typecheck` | kiểm tra TypeScript |
| `npm run studio` | mở Remotion Studio để xem fixture và từng component |
| `npm run check-component -- <Tên>` | kiểm tra một component (tsc, props mẫu, ảnh tĩnh, pixel, snapshot) |
| `npm run check-all` | kiểm tra cả 14 component; thêm `-- --update` để ghi lại snapshot khi cố ý đổi hình |
| `npm run build-registry` | sinh `registry.json` và `schema/episode.schema.json` cho backend |
| `npm run check-registry` | báo lỗi nếu hai file trên chưa sinh lại |
| `npm run render -- <episode.json>` | render `renders/long.mp4` trong thư mục episode |
| `npm run render -- <episode.json> --short 6-37 --hook "..."` | render một Short |
| `npm run render -- <episode.json> --thumbnail <thumb.json>` | render thumbnail PNG |
| `npm run render -- <episode.json> --contact-sheet` | render lưới ảnh các cảnh |
| `npm run bench` | đo tốc độ render, ghi `docs/superpowers/notes/2026-12-09-render-benchmark.md` |

## Thêm component mới

1. Tạo `packs/styles/flat-vector/components/<Tên>.tsx`: export default `defineComponent({ meta, schema, Component })`. Dùng `useLayout()` (đơn vị `u`, vùng `safe`), không dùng pixel cứng; chuyển động chỉ theo số khung hình; ngẫu nhiên dùng `random(seed)`.
2. Thêm vào mảng `components` trong `packs/styles/flat-vector/index.ts`.
3. `npm run build-registry`, rồi `npm run check-component -- <Tên>` hai lần (lần đầu ghi snapshot).
4. Commit component, `registry.json` và snapshot.

## Tài nguyên và giấy phép

Đồ vật lấy từ Microsoft Fluent Emoji (MIT), font Inter (OFL), bản đồ us-atlas (ISC): xem `packs/styles/flat-vector/assets/LICENSES.md`. Muốn thêm đồ vật: thêm tên vào `scripts/fluent-list.json`, chạy `npm run fetch-assets` rồi `npm run build-registry`.
Remotion miễn phí cho cá nhân và công ty tối đa 3 người; kiểm tra lại điều khoản khi kênh có doanh thu.
````

- [ ] **Step 7: Nghiệm thu đầy đủ**

```bash
npx vitest run && npm run typecheck && npm run check-registry && npm run check-all
cd ../backend && .venv/Scripts/python -m pytest -q && .venv/Scripts/python -m engine validate
```

Expected: mọi test studio PASS; `check-all` in `OK: 14 component(s)`; backend 96 test PASS và `OK: 1 channel(s), 2 format(s), 1 style(s)`. Bốn đầu ra render ở Task 10 đã có. File kết quả bench đã ghi.

- [ ] **Step 8: Commit**

```bash
cd .. && git add studio/scripts/bench.ts studio/tests/bench.test.ts studio/README.md docs/superpowers/notes/2026-12-09-render-benchmark.md
git commit -m "feat(studio): render benchmark, README and acceptance run

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
