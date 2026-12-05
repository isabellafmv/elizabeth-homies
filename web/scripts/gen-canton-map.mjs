// Builds src/lib/cantonMap.ts: the 26 canton outlines as SVG paths for the setup screen.
// Run once when boundaries change (not part of the build; the app has no map dependency):
//   mkdir -p /tmp/swissmap && (cd /tmp/swissmap && npm init -y && npm i swiss-maps@4.7.0 topojson-client@3 topojson-simplify@3 d3-geo@3)
//   node scripts/gen-canton-map.mjs /tmp/swissmap src/lib/cantonMap.ts 3e-4 0
// Data: swiss-maps (2026 boundaries), source Federal Statistical Office (BFS), GEOSTAT / swisstopo;
// attribution required, shown under the map. Geometry ids are the BFS canton numbers 1-26.
import { createRequire } from 'node:module'
import { readFileSync, writeFileSync } from 'node:fs'
const pkgDir = process.argv[2], out = process.argv[3], tol = Number(process.argv[4] ?? 0)
const require = createRequire(pkgDir + '/package.json')
const topo = require('topojson-client'), d3 = require('d3-geo')
let simplify = null
try { simplify = require('topojson-simplify') } catch {}
let t = JSON.parse(readFileSync(pkgDir + '/node_modules/swiss-maps/2026/ch-combined.json'))
if (simplify && tol) t = simplify.simplify(simplify.presimplify(t), tol)
const CODES = ['ZH','BE','LU','UR','SZ','OW','NW','GL','ZG','FR','SO','BS','BL','SH','AR','AI','SG','GR','AG','TG','TI','VD','VS','NE','GE','JU']
const cantons = topo.feature(t, t.objects.cantons)
const W = 800, H = 520
const proj = d3.geoMercator().fitExtent([[4, 4], [W - 4, H - 4]], cantons)
const path = d3.geoPath(proj).digits(Number(process.argv[5] ?? 1))
const rows = cantons.features.map((f) => {
  const code = CODES[Number(f.id) - 1]
  // Label at the largest polygon's centroid (exclaves would pull a plain centroid off).
  const polys = f.geometry.type === 'MultiPolygon' ? f.geometry.coordinates.map((c) => ({ type: 'Polygon', coordinates: c })) : [f.geometry]
  const main = polys.reduce((a, b) => (d3.geoArea(b) > d3.geoArea(a) ? b : a))
  const [x, y] = path.centroid(main)
  return { code, d: path(f), x: Math.round(x), y: Math.round(y), area: Math.round(path.area(f)) }
}).sort((a, b) => a.code.localeCompare(b.code))
const lakes = topo.feature(t, t.objects.lakes).features.filter((f) => path.area(f) > 250).map((f) => path(f))
const ts = `// Generated from swiss-maps 4.7.0 (2026 boundaries; source: Federal Statistical Office (BFS), GEOSTAT / swisstopo).
// Mercator projection fitted to a ${W}x${H} viewBox. Regenerate rather than edit by hand.
export const MAP_W = ${W}
export const MAP_H = ${H}
export interface CantonShape { code: string; d: string; x: number; y: number; area: number }
export const CANTON_SHAPES: CantonShape[] = ${JSON.stringify(rows)}
export const LAKE_PATHS: string[] = ${JSON.stringify(lakes)}
`
writeFileSync(out, ts)
console.log('bytes', ts.length, 'cantons', rows.length, 'lakes', lakes.length)
console.log(rows.map((r) => `${r.code}:${r.area}`).join(' '))
