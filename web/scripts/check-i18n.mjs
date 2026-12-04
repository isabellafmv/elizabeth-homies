// Every template must exist in every language (de, fr required; en, it bonus).
// tests/test_i18n.py checks the engine's ids against de/fr; this checks all four files agree.
import { readFileSync } from 'node:fs'

const langs = ['de', 'fr', 'en', 'it']
const dicts = Object.fromEntries(langs.map((l) => [l, JSON.parse(readFileSync(new URL(`../src/i18n/${l}.json`, import.meta.url)))]))
const all = new Set(langs.flatMap((l) => Object.keys(dicts[l])))
const gaps = langs.flatMap((l) => [...all].filter((k) => !(k in dicts[l])).map((k) => `${l}: ${k}`))
const empty = langs.flatMap((l) => Object.entries(dicts[l]).filter(([, v]) => !String(v).trim()).map(([k]) => `${l}: ${k} (empty)`))
if (gaps.length || empty.length) {
  console.error([...gaps, ...empty].join('\n'))
  process.exit(1)
}
console.log(`i18n OK: ${all.size} templates in ${langs.join(', ')}`)
