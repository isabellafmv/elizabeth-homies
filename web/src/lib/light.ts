// The traffic light on each result card, derived from the engine's answer.
// The engine never returns a colour: it returns a status, the canton verdict,
// coverage and may_vaccinate_here. This file is the one place that turns those
// into what the pharmacist sees first.
import type { VaccineAnswer } from '../api/contracts'

export type Light = 'green' | 'amber' | 'red' | 'grey'

/** Hackathon reference date (data pack README); the engine uses the same. */
export const TODAY = '2026-12-05'

const NEEDED = new Set(['due', 'booster_due', 'catch_up'])

export function lightOf(a: VaccineAnswer, requested = false, today = TODAY): Light {
  // Doctor needed: a hard stop or a medical order.
  if (a.status === 'doctor_needed') return 'red'
  const permission = a.canton?.permission
  if (NEEDED.has(a.status)) {
    // Needed, but this pharmacy's canton doesn't allow it: refer.
    if (permission && permission !== 'allowed' && permission !== 'uncertain') return 'red'
    // Give it here today, and basic insurance pays.
    if (a.may_vaccinate_here && a.coverage === 'covered') return 'green'
    // Possible, with a catch: the patient pays, coverage or canton unclear, a fact still open.
    return 'amber'
  }
  // Something still has to be clarified (e.g. an unclear booklet entry).
  if (a.status === 'info_missing') return 'amber'
  // Not due yet, but a next dose is planned.
  if (a.next_date && a.next_date > today) return 'amber'
  // Not recommended, but the patient asked and the canton allows it: possible if they pay.
  if (requested && permission === 'allowed') return 'amber'
  return 'grey'
}

export const LIGHT_ORDER: Record<Light, number> = { red: 0, green: 1, amber: 2, grey: 3 }
