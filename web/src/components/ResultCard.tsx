import type { Citation, VaccineAnswer } from '../api/contracts'
import { TODAY, type Light } from '../lib/light'
import { mergeReasons } from '../lib/reasons'
import type { T } from '../types'

interface Props {
  T: T
  answer: VaccineAnswer
  light: Light
  versions: string
  open: boolean
  onToggle: () => void
  onPatient: (() => void) | null
  onReminder: (() => void) | null
}

// One card per vaccine: traffic light, allowed here or doctor needed, covered or
// not, one-line why, then 'Show calculation' and the sources.
export function ResultCard({ T, answer: a, light, versions, open, onToggle, onPatient, onReminder }: Props) {
  const upcoming = a.next_date && a.next_date > TODAY ? a.next_date : null
  return (
    <article className={`result ${light}`}>
      <div className="light" aria-hidden="true" />
      <div className="body">
        <div className="row">
          <h3>{T(`vaccine_${a.vaccine}`)}</h3>
          <span className="status">{T(`light_${light}`)}</span>
        </div>
        {mergeReasons(a.reasons ?? []).map((r, i) => <p key={i} className="why">{T(r.template, r.params)}</p>)}
        <div className="facts">
          <span className="fact">{T(`status_${a.status}`)}</span>
          {upcoming && <span className="fact">{T('ui_next_date', { date: upcoming })}</span>}
          {a.canton && <span className="fact">{T(`canton_${a.canton.permission}`, { canton: a.canton.canton })}</span>}
          {a.canton?.low_confidence && <span className="fact warn">{T('ui_low_confidence')}</span>}
          {a.coverage && a.coverage !== 'unknown' && <span className="fact">{T(`coverage_${a.coverage}`)}</span>}
          {a.missing_facts && a.missing_facts.length > 0 && (
            <span className="fact warn">{T('ui_missing')}: {a.missing_facts.map((f) => T(`fact_${f}`)).join(', ')}</span>
          )}
        </div>
        <div className="actions">
          <button type="button" onClick={onToggle} aria-expanded={open}>{T(open ? 'hide_calc' : 'show_calc')}</button>
          {onPatient && <button type="button" onClick={onPatient}>{T('patient_why')}</button>}
          {onReminder && <button type="button" onClick={onReminder}>{T('reminder_download')}</button>}
        </div>
        {open && (
          <div className="calc">
            {a.calculation && a.calculation.length > 0 && (
              <ol>{a.calculation.map((c, i) => <li key={i}>{T(c.template, c.params)}</li>)}</ol>
            )}
            <h4>{T('sources')}</h4>
            <SourceList T={T} citations={[...(a.citations ?? []), ...(a.canton ? [a.canton.citation] : [])]} />
            {a.canton?.conflict_note && <p className="hint">{a.canton.conflict_note}</p>}
            <p className="version">{versions}</p>
          </div>
        )}
      </div>
    </article>
  )
}

/** Verbatim passage, then document, page, title and version. MOCK placeholders are shown as such. */
/** `idPrefix` numbers the passages [P1]..[Pn] and gives each an id (`${idPrefix}${n}`),
 * so an assistant summary can link to them. */
export function SourceList({ T, citations, idPrefix }: { T: T; citations: Citation[]; idPrefix?: string }) {
  return (
    <ul className="sources">
      {citations.map((c, i) => {
        const mock = c.quote.startsWith('MOCK')
        return (
          <li key={i} className={mock ? 'mock-quote' : ''} id={idPrefix ? `${idPrefix}${i + 1}` : undefined}
            tabIndex={idPrefix ? -1 : undefined}>
            {idPrefix && <span className="pnum">[P{i + 1}] </span>}
            {mock ? <span>{c.quote}</span> : <q>{c.quote}</q>}
            <span className="cite">
              <code>{c.doc_id}</code>
              {c.page ? ` · ${T('page_short', { page: c.page })}` : ''}
              {c.title ? ` · ${c.title}` : ''}
              {c.version ? ` · ${c.version}` : ''}
            </span>
          </li>
        )
      })}
    </ul>
  )
}
