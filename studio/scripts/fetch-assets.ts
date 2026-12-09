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
