// mergeReasons (src/lib/reasons.ts): one line per co-administration template, the other vaccines as a list.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { mergeReasons } from '../src/lib/reasons.ts'

test('same template, only "other" differs: one line with the list, order kept', () => {
  const out = mergeReasons([
    { template: 'pneumo_recommended_65', params: {} },
    { template: 'coadmin_unknown', params: { other: 'influenza' } },
    { template: 'canton_conf_sources_disagree', params: { canton: 'NE' } },
    { template: 'coadmin_unknown', params: { other: 'covid19' } },
    { template: 'coadmin_unknown', params: { other: 'dtp' } },
  ])
  assert.deepEqual(out.map((r) => r.template), ['pneumo_recommended_65', 'coadmin_unknown', 'canton_conf_sources_disagree'])
  assert.deepEqual(out[1].params.other, ['influenza', 'covid19', 'dtp'])
})

test('different templates or other params stay apart; duplicates collapse', () => {
  const out = mergeReasons([
    { template: 'coadmin_unknown', params: { other: 'influenza' } },
    { template: 'coadmin_rsv_flu_covid', params: { other: 'covid19' } },
    { template: 'coadmin_unknown', params: { other: 'influenza' } },
  ])
  assert.equal(out.length, 2)
  assert.deepEqual(out[0].params.other, ['influenza'])
})

test('reasons without "other" pass through unchanged', () => {
  assert.deepEqual(mergeReasons([{ template: 'x', params: { canton: 'NE' } }, { template: 'y' }]),
    [{ template: 'x', params: { canton: 'NE' } }, { template: 'y', params: {} }])
})
