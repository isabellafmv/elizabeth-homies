// Patient information per vaccine, for the patient sheet, the patient "Why?" view and the
// pharmacist's "Patient info" link: Protects against · What to expect · Cost.
// Fixed texts only: the engine sends template ids with their sources (VaccineAnswer.patient_info,
// engine/rules/_patient_info.yaml); cost comes from the answer's own coverage (lib/patientInfo.ts: costSection).
// A section without a source is not shown, and nothing here is written by a model.
import type { Citation, PatientInfo, VaccineAnswer } from '../api/contracts'
import { costSection, sourceLines } from '../lib/patientInfo'
import type { T } from '../types'

function Section({ T, title, texts, citations, extra }: { T: T; title: string; texts: string[]; citations: Citation[]; extra?: string }) {
  return (
    <section className="pt-section">
      <h4>{title}</h4>
      {texts.map((x, i) => <p key={i}>{x}</p>)}
      {extra && <p className="pt-ask">{extra}</p>}
      <p className="sheet-source">{T('sheet_source')}: {sourceLines(T, citations).join('; ')}</p>
    </section>
  )
}

export function PatientInfoSections({ T, answer: a }: { T: T; answer: VaccineAnswer }) {
  const info = a.patient_info ?? []
  const of = (...kinds: PatientInfo['section'][]) => info.filter((p) => kinds.includes(p.section))
  const benefit = of('benefit')
  // The general safety sentence comes only with a vaccine's own side effects (engine/patient_info.py).
  const effects = of('side_effects').length ? of('side_effects', 'general_safety') : []
  const cost = costSection(a)
  const render = (ps: PatientInfo[]) => ps.map((p) => T(p.text.template, p.text.params ?? {}))
  const cites = (ps: PatientInfo[]) => ps.flatMap((p) => p.citations ?? [])
  if (!benefit.length && !effects.length && !cost) return null
  return (
    <div className="pt-info">
      {benefit.length > 0 && <Section T={T} title={T('pt_section_benefit')} texts={render(benefit)} citations={cites(benefit)} />}
      {effects.length > 0 && (
        <Section T={T} title={T('pt_section_side_effects')} texts={render(effects)} citations={cites(effects)}
          extra={T('pt_ask_pharmacist')} />
      )}
      {cost && <Section T={T} title={T('pt_section_cost')} texts={[cost.texts.map((x) => T(x.template, x.params ?? {})).join(' ')]} citations={cost.citations} />}
    </div>
  )
}
