// The map on the setup screen (src/lib/cantonMap.ts, generated) must offer exactly the app's cantons.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { CANTON_SHAPES, MAP_H, MAP_W } from '../src/lib/cantonMap.ts'
import { CANTONS } from '../src/lib/constants.ts'

test('one shape per canton, same codes as CANTONS', () => {
  assert.deepEqual(CANTON_SHAPES.map((c) => c.code).sort(), [...CANTONS].sort())
})

test('labels sit inside the map and every shape has a path', () => {
  for (const c of CANTON_SHAPES) {
    assert.ok(c.d.startsWith('M'), c.code)
    assert.ok(c.x > 0 && c.x < MAP_W && c.y > 0 && c.y < MAP_H, c.code)
  }
})

test('every canton has a name in all four languages', () => {
  for (const lang of ['de', 'fr', 'en', 'it']) {
    const d = JSON.parse(readFileSync(new URL(`../src/i18n/${lang}.json`, import.meta.url), 'utf8'))
    for (const c of CANTONS) assert.ok(d[`canton_name_${c}`], `${lang}: ${c}`)
  }
})
