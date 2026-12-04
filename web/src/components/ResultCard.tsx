import { useState } from 'react'
import type { VaccineAnswer } from '../api/contracts'
import { t, type Lang } from '../i18n'

// One card per vaccine: traffic light, allowed here or doctor needed, covered or
// not, one-line why, then 'Show calculation' and the sources. WP4 owns the design.
export function ResultCard({ answer, lang }: { answer: VaccineAnswer; lang: Lang }) {
  const [open, setOpen] = useState(false)
  const light = answer.may_vaccinate_here ? 'green' : answer.status === 'doctor_needed' ? 'red' : 'amber'
  return (
    <article className={`card ${light}`}>
      <header>
        <h3>{t(lang, `vaccine_${answer.vaccine}`)}</h3>
        <span className="pill">{t(lang, `status_${answer.status}`)}</span>
      </header>
      <p className="verdict">
        {answer.may_vaccinate_here ? t(lang, 'ui_may_vaccinate_here') : t(lang, 'ui_not_here')}
        {answer.canton && ` · ${t(lang, `canton_${answer.canton.permission}`, { canton: answer.canton.canton })}`}
        {answer.coverage && ` · ${t(lang, `coverage_${answer.coverage}`)}`}
      </p>
      {answer.reasons?.map((r, i) => <p key={i}>{t(lang, r.template, r.params)}</p>)}
      {answer.missing_facts && answer.missing_facts.length > 0 && (
        <p className="missing">{t(lang, 'ui_missing')}: {answer.missing_facts.map((f) => t(lang, `fact_${f}`)).join(', ')}</p>
      )}
      <button type="button" onClick={() => setOpen(!open)}>{t(lang, 'ui_show_calculation')}</button>
      {open && (
        <div className="details">
          <ol>{answer.calculation?.map((c, i) => <li key={i}>{t(lang, c.template, c.params)}</li>)}</ol>
          {answer.citations?.map((c, i) => (
            <blockquote key={i}>
              “{c.quote}”
              <footer>{c.doc_id}{c.page ? `, p. ${c.page}` : ''}{c.title ? ` · ${c.title}` : ''}{c.version ? ` · ${c.version}` : ''}</footer>
            </blockquote>
          ))}
        </div>
      )}
    </article>
  )
}
