// Unit tests for the booklet view layout (src/lib/bookletLayout.ts): `npm test`.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { hasPositions, layoutBooklet } from '../src/lib/bookletLayout.ts'

test('rows land on their photo, page side and row; gaps stay empty', () => {
  const l = layoutBooklet([
    { photo: 0, page: 2, row: 1, section: 'dtp_polio' },
    { photo: 0, page: 2, row: 3, section: 'dtp_polio' },
    { photo: 1, page: 3, row: 2, section: 'influenza' },
  ])
  assert.equal(l.spreads.length, 2)
  const [left0, right0] = l.spreads[0].pages
  assert.deepEqual([left0.page, left0.side, left0.rows.length], [1, 'left', 0])
  assert.deepEqual([right0.page, right0.side, right0.section], [2, 'right', 'dtp_polio'])
  assert.deepEqual(right0.rows.map((r) => r.items), [[0], [], [1]])
  assert.deepEqual(l.spreads[1].pages[0].rows.map((r) => r.items), [[], [2]])
  assert.deepEqual(l.unplaced, [])
})

test('a photo with nothing read still gets its spread', () => {
  const l = layoutBooklet([{ photo: 2, page: 5, row: 1, section: 'other' }])
  assert.deepEqual(l.spreads.map((s) => s.photo), [0, 1, 2])
  assert.equal(l.spreads[1].pages[0].rows.length, 0)
})

test('two entries on one printed row are both kept', () => {
  const l = layoutBooklet([{ photo: 0, page: 1, row: 1 }, { photo: 0, page: 1, row: 1 }])
  assert.deepEqual(l.spreads[0].pages[0].rows[0].items, [0, 1])
})

test('rows without a position, or with a page not on their photo, are never placed', () => {
  const l = layoutBooklet([{ photo: 0, page: 2, row: 1 }, {}, { photo: 0, page: 7, row: 1 }, { photo: 1, page: 3 }])
  assert.deepEqual(l.unplaced, [1, 2, 3])
  assert.equal(hasPositions([{}, { photo: 0, page: 9, row: 1 }]), false)
  assert.equal(hasPositions([{ photo: 0, page: 1, row: 1 }]), true)
})

test('the page heading is the section most rows sit under', () => {
  const l = layoutBooklet([
    { photo: 0, page: 2, row: 1, section: 'influenza' },
    { photo: 0, page: 2, row: 2, section: 'other' },
    { photo: 0, page: 2, row: 3, section: 'other' },
  ])
  assert.equal(l.spreads[0].pages[1].section, 'other')
})
