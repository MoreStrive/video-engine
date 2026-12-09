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
