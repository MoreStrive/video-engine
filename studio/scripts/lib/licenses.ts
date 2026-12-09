import fs from 'node:fs';
import path from 'node:path';
import { STUDIO_ROOT } from './paths';

const MIT = `MIT License

Copyright (c) Microsoft Corporation.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.`;

const readLicense = (pkg: string) =>
  fs.readFileSync(path.join(STUDIO_ROOT, 'node_modules', pkg, 'LICENSE'), 'utf8').replace(/\r\n/g, '\n').trim();

/** Full verbatim licence notices for the pack assets; licence files are copied from node_modules. */
export function buildLicenses(): string {
  return `# Giấy phép tài nguyên của Style Pack flat-vector

| Tài nguyên | Nguồn | Giấy phép |
|---|---|---|
| \`fluent/*.svg\` | Microsoft Fluent Emoji (bản Flat), https://github.com/microsoft/fluentui-emoji | MIT |
| \`fonts/inter-*.woff2\` | Inter, qua gói npm @fontsource/inter | SIL Open Font License 1.1 |
| \`maps/us-states.json\` | us-atlas (Mike Bostock), dữ liệu U.S. Census Bureau | ISC |

## Fluent Emoji (microsoft/fluentui-emoji)

${MIT}

## Inter (@fontsource/inter)

${readLicense('@fontsource/inter')}

## us-atlas

${readLicense('us-atlas')}
`;
}
