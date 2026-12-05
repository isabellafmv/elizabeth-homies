// Counter assistant panel (docs/counter-assistant.md, WP4 part).
// Search: verbatim passages with document, page and version.
// Ask: the server routes and scrubs the question; we show exactly what would
// leave the pharmacy, redactions highlighted, and send only on click.
// Rule questions never go anywhere: they point to the result card.
// State lives in this component only; "Clear session" remounts it (App key).
import { useState, type FormEvent, type ReactNode } from 'react'
import { USE_MOCK, assistantAsk, assistantPrepare, assistantSearch } from '../api/client'
import type { AskResponse, Citation, KnownValues, Layer, PatientFacts, PrepareResponse } from '../api/contracts'
import type { T } from '../types'
import { SourceList } from './ResultCard'

interface Props {
  T: T
  canton: string | null
  facts: PatientFacts | null      // the session's facts, for the coarse context
  known: KnownValues              // values to remove by exact match (e.g. birth date)
  today: string
  onShowResults: (() => void) | null
  onClose: () => void
}

type Tab = 'search' | 'ask'

export function AssistantPanel({ T, canton, facts, known, today, onShowResults, onClose }: Props) {
  const [tab, setTab] = useState<Tab>('ask')
  return (
    <aside className="assistant card" aria-label={T('assistant_title')}>
      <div className="row">
        <h2>{T('assistant_title')}</h2>
        <button type="button" className="link" onClick={onClose}>{T('assistant_close')} ✕</button>
      </div>
      <p className="hint">{T('assistant_hint')}</p>
      {USE_MOCK && <p className="mock">{T('assistant_mock_note')}</p>}
      <div className="segmented" role="tablist">
        {(['ask', 'search'] as const).map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? 'active' : ''}
            onClick={() => setTab(t)}>{T(`assistant_tab_${t}`)}</button>
        ))}
      </div>
      {tab === 'search'
        ? <SearchTab T={T} />
        : <AskTab T={T} canton={canton} facts={facts} known={known} today={today} onShowResults={onShowResults} />}
    </aside>
  )
}

function SearchTab({ T }: { T: T }) {
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<Citation[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!query.trim()) return
    assistantSearch(query).then((r) => { setHits(r.passages); setError(null) }).catch((x) => setError(String(x)))
  }
  return (
    <form onSubmit={submit} className="assistant-form">
      <label className="sr-label" htmlFor="assistant-search">{T('assistant_tab_search')}</label>
      <div className="inline">
        <input id="assistant-search" type="search" value={query} placeholder={T('assistant_search_placeholder')}
          onChange={(e) => setQuery(e.target.value)} />
        <button type="submit" className="primary">{T('assistant_search_button')}</button>
      </div>
      {error && <p className="error" role="alert">{T('ui_api_error')} ({error})</p>}
      {hits && (hits.length ? <SourceList T={T} citations={hits} /> : <p className="muted">{T('assistant_no_results')}</p>)}
    </form>
  )
}

type AskProps = Omit<Props, 'onClose'>

function AskTab({ T, canton, facts, known, today, onShowResults }: AskProps) {
  const [question, setQuestion] = useState('')
  const [prep, setPrep] = useState<PrepareResponse | null>(null)
  const [answer, setAnswer] = useState<AskResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fail = (x: unknown) => { setError(String(x)); setBusy(false) }
  const preview = (e: FormEvent) => {
    e.preventDefault()
    if (!question.trim()) return
    setBusy(true); setAnswer(null)
    assistantPrepare({ question, canton, facts: facts ?? {}, known, today })
      .then((r) => { setPrep(r); setError(null); setBusy(false) }).catch(fail)
  }
  const send = () => {
    if (!prep?.outgoing_text || !prep.token) return
    setBusy(true)
    assistantAsk(prep.outgoing_text, prep.token).then((r) => { setAnswer(r); setError(null); setBusy(false) }).catch(fail)
  }
  const edit = () => { setPrep(null); setAnswer(null) }

  return (
    <div className="assistant-form">
      {!prep && (
        <form onSubmit={preview}>
          <label className="sr-label" htmlFor="assistant-question">{T('assistant_tab_ask')}</label>
          <textarea id="assistant-question" rows={3} maxLength={1000} value={question}
            placeholder={T('assistant_ask_placeholder')} onChange={(e) => setQuestion(e.target.value)} />
          <div className="actions">
            <button type="submit" className="primary" disabled={busy || !question.trim()}>{T('assistant_prepare_button')}</button>
          </div>
        </form>
      )}

      {prep?.route === 'rules' && (
        <div className="assistant-rules" role="status">
          <h3>{T('assistant_rules_title')}</h3>
          <p>{T(prep.message.template, prep.message.params)}</p>
          {/* Same-visit questions: the rules' answer per pair, with its sources. 'unknown' is said as such. */}
          {(prep.coadministration ?? []).map((n) => (
            <div key={n.vaccines.join('+')} className={`coadmin ${n.outcome}`}>
              <p><strong>{n.vaccines.map((v) => T(`vaccine_${v}`)).join(' + ')}</strong>: {T(n.reason.template, { ...n.reason.params, other: n.vaccines[1] })}</p>
              {n.citations && n.citations.length > 0 && <SourceList T={T} citations={n.citations} />}
            </div>
          ))}
          <div className="actions">
            {onShowResults && <button type="button" className="primary" onClick={onShowResults}>{T('assistant_show_card')}</button>}
            <button type="button" onClick={edit}>{T('assistant_edit')}</button>
          </div>
        </div>
      )}

      {prep?.route === 'model' && prep.outgoing_text && !answer && (
        <div className="assistant-preview">
          <h3>{T('assistant_preview_title')}</h3>
          <p className="hint">{T(prep.message.template, prep.message.params)}</p>
          {prep.layers && prep.layers.length > 0 && <Layers T={T} layers={prep.layers} />}
          <pre className="outgoing">{highlight(prep.outgoing_text, prep.redactions ?? [], T('assistant_redaction'))}</pre>
          {!prep.token && <p className="warn-text" role="alert">{T('assistant_send_blocked')}</p>}
          <div className="actions">
            <button type="button" className="primary" disabled={busy || !prep.token} onClick={send}>{T('assistant_send')}</button>
            <button type="button" onClick={edit}>{T('assistant_edit')}</button>
          </div>
        </div>
      )}

      {answer && (
        <div className="assistant-answer">
          <h3>{T('assistant_answer_title')}</h3>
          <p>{T(answer.answer.template, answer.answer.params)}</p>
          {answer.summary && <Summary T={T} text={answer.summary} model={answer.model ?? ''} />}
          {answer.summary_note && <p className="hint" role="status">{T(answer.summary_note.template, answer.summary_note.params)}</p>}
          {/* The passages are the answer: always shown, numbered for the summary's [Pn] links. */}
          <SourceList T={T} citations={answer.citations} idPrefix={PASSAGE_ID} />
          <div className="actions"><button type="button" onClick={edit}>{T('assistant_edit')}</button></div>
        </div>
      )}
      {error && <p className="error" role="alert">{T('ui_api_error')} ({error})</p>}
    </div>
  )
}

const PASSAGE_ID = 'assistant-passage-'

/** The model's summary, labelled as such. Each [Pn] jumps to passage n below. The server
 * only lets through summaries in which every sentence cites a passage that was sent. */
function Summary({ T, text, model }: { T: T; text: string; model: string }) {
  const go = (n: string) => {
    const el = document.getElementById(`${PASSAGE_ID}${n}`)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    el?.focus({ preventScroll: true })
  }
  return (
    <div className="summary">
      <p className="tag">{T('assistant_ai_summary', { model })}</p>
      <p>
        {text.split(/(\[P\d+\])/).map((part, i) => {
          const m = /^\[P(\d+)\]$/.exec(part)
          return m
            ? <button key={i} type="button" className="link pref" aria-label={T('assistant_go_to_passage', { n: m[1] })}
                onClick={() => go(m[1])}>{part}</button>
            : <span key={i}>{part}</span>
        })}
      </p>
    </div>
  )
}

/** Which privacy layers ran on this question: 1 patterns, 2 local detection model, 3 local rewrite. */
function Layers({ T, layers }: { T: T; layers: Layer[] }) {
  return (
    <ul className="layers">
      {layers.map((l) => (
        <li key={l.layer} className={`layer ${l.status}`}>
          {T(`assistant_layer_${l.layer}`)} · {T(`assistant_layer_status_${l.status}`)}
          {l.status === 'applied' && l.hits ? ` (${l.hits})` : ''}
        </li>
      ))}
    </ul>
  )
}

/** The outgoing text with each redaction marked, so the pharmacist sees what was removed. */
function highlight(text: string, red: { kind: string; start: number; end: number }[], removed: string): ReactNode[] {
  const out: ReactNode[] = []
  let pos = 0
  for (const r of [...red].sort((a, b) => a.start - b.start)) {
    if (r.start > pos) out.push(text.slice(pos, r.start))
    out.push(<mark key={r.start} title={`${r.kind}: ${removed}`}>{text.slice(r.start, r.end)}</mark>)
    pos = r.end
  }
  out.push(text.slice(pos))
  return out
}
