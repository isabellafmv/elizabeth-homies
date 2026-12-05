// Counter assistant panel (docs/counter-assistant.md, WP4 part).
// Search: verbatim passages with document, page and version.
// Ask: the server routes and scrubs the question (no patient data leaves), then it is
// answered at once; what was sent is shown with the answer, redactions highlighted.
// If a privacy layer is down, nothing is sent (fail closed).
// Rule questions (may I, is it due, is it covered) are answered by the rules: the result
// card for the vaccine named. The model only adds background from the documents.
// A chat: questions one after another, follow-ups understood; an open fact is answered with
// yes / no right in the chat. State lives in this component only; "Clear session" remounts it.
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { USE_MOCK, assistantAsk, assistantPrepare, assistantSearch, evaluate } from '../api/client'
import type { AskResponse, Citation, KnownValues, Layer, PatientFacts, PrepareResponse, RiskRow, SummaryPart, VaccineAnswer } from '../api/contracts'
import { YES_NO_FACTS, type T } from '../types'
import { ResultCard, SourceList } from './ResultCard'
import { lightOf } from '../lib/light'

interface Props {
  T: T
  canton: string | null
  facts: PatientFacts | null      // the session's facts, for the coarse context
  known: KnownValues              // values to remove by exact match (e.g. birth date)
  today: string
  onShowResults: (() => void) | null
  onAnswer: (fact: string, value: 'yes' | 'no') => void   // a yes / no given in the chat goes into the session
  onClose: () => void
}

type Tab = 'search' | 'ask'

export function AssistantPanel({ T, canton, facts, known, today, onShowResults, onAnswer, onClose }: Props) {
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
      {/* Both stay mounted, so switching tabs keeps the chat. */}
      <div hidden={tab !== 'search'}><SearchTab T={T} /></div>
      <div hidden={tab !== 'ask'}>
        <AskTab T={T} canton={canton} facts={facts} known={known} today={today}
          onShowResults={onShowResults} onAnswer={onAnswer} />
      </div>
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

/** One question and its answer in the chat. */
interface Turn {
  id: number
  question: string
  prep?: PrepareResponse
  answer?: AskResponse
  error?: string
  busy: boolean
}

/** The chat: questions and answers one after another, follow-ups ("und Covid?") understood.
 * Kept in this component only, never stored; "Clear session" empties it. */
function AskTab({ T, canton, facts, known, today, onShowResults, onAnswer }: AskProps) {
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const nextId = useRef(1)
  const end = useRef<HTMLDivElement>(null)
  const busy = turns.some((t) => t.busy)
  const update = (id: number, p: Partial<Turn>) => setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, ...p } : t)))

  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [turns.length])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const q = question.trim()
    if (!q || busy) return
    const id = nextId.current++
    const previous = turns.map((t) => t.question)
    setTurns((ts) => [...ts, { id, question: q, busy: true }])
    setQuestion('')
    assistantPrepare({ question: q, previous, canton, facts: facts ?? {}, known, today })
      .then((prep) => {
        update(id, { prep })
        // Only the scrubbed question leaves; no token = a privacy layer is down: send nothing.
        if (!prep.outgoing_text || !prep.token) { update(id, { busy: false }); return }
        return assistantAsk(prep.outgoing_text, prep.token).then((answer) => update(id, { answer, busy: false }))
      })
      .catch((x) => update(id, { error: String(x), busy: false }))
  }

  return (
    <div className="assistant-form chat">
      {turns.map((t) => (
        <TurnView key={t.id} T={T} turn={t} canton={canton} facts={facts} today={today}
          onAnswer={onAnswer} onShowResults={onShowResults} />
      ))}
      <div ref={end} />
      <form onSubmit={submit} className="chat-input">
        <label className="sr-label" htmlFor="assistant-question">{T('assistant_tab_ask')}</label>
        <textarea id="assistant-question" rows={2} maxLength={1000} value={question}
          placeholder={T(turns.length ? 'assistant_follow_up_placeholder' : 'assistant_ask_placeholder')}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit() } }} />
        <div className="actions">
          <button type="submit" className="primary" disabled={busy || !question.trim()}>
            {busy ? T('assistant_thinking') : T('assistant_ask_button')}</button>
          {turns.length > 0 && <button type="button" disabled={busy} onClick={() => setTurns([])}>{T('assistant_clear_chat')}</button>}
        </div>
      </form>
    </div>
  )
}

interface TurnProps {
  T: T
  turn: Turn
  canton: string | null
  facts: PatientFacts | null
  today: string
  onAnswer: (fact: string, value: 'yes' | 'no') => void
  onShowResults: (() => void) | null
}

function TurnView({ T, turn, canton, facts, today, onAnswer, onShowResults }: TurnProps) {
  const { prep, answer } = turn
  const prefix = `${PASSAGE_ID}${turn.id}-`
  return (
    <div className="turn">
      <p className="bubble you">{turn.question}</p>
      <div className="bubble assistant-reply">
        {prep?.route === 'rules' && (
          <div className="assistant-rules" role="status">
            <p className="tag">{T('assistant_rules_title')}</p>
            <p>{T(prep.message.template, prep.message.params)}</p>
            {/* Same-visit questions: the rules' answer per pair, with its sources. 'unknown' is said as such. */}
            {(prep.coadministration ?? []).map((n) => (
              <div key={n.vaccines.join('+')} className={`coadmin ${n.outcome}`}>
                <p><strong>{n.vaccines.map((v) => T(`vaccine_${v}`)).join(' + ')}</strong>: {T(n.reason.template, { ...n.reason.params, other: n.vaccines[1] })}</p>
                {n.citations && n.citations.length > 0 && <SourceList T={T} citations={n.citations} />}
              </div>
            ))}
            {/* Impfplan Tabelle 5: the conditions named, verbatim, and the vaccinations to consider. */}
            {prep.risk_rows && prep.risk_rows.length > 0 && (
              <RiskRows T={T} rows={prep.risk_rows} sources={prep.risk_sources ?? []} />
            )}
            {prep.answers && prep.answers.length > 0 && canton && (
              <RuleAnswers T={T} initial={prep.answers} canton={canton} facts={facts} today={today}
                example={prep.example_facts ?? null} onAnswer={onAnswer} onShowResults={onShowResults} />
            )}
          </div>
        )}
        {prep?.outgoing_text && !prep.token && (
          <div className="assistant-preview">
            <p className="warn-text" role="alert">{T('assistant_send_blocked')}</p>
            {prep.layers && prep.layers.length > 0 && <Layers T={T} layers={prep.layers} />}
          </div>
        )}
        {turn.busy && <p className="muted" role="status">{T('assistant_thinking')}</p>}
        {answer && (
          <div className="assistant-answer">
            {(answer.summary || prep?.route !== 'rules') && <p>{T(answer.answer.template, answer.answer.params)}</p>}
            {answer.summary && <Summary T={T} text={answer.summary} parts={answer.parts ?? []} score={answer.score ?? null}
              model={answer.model ?? ''} prefix={prefix} general={answer.summary_source === 'general'} />}
            {/* A rule question already has the rules' answer above: a "documents don't answer" note
                about the optional background would read as if the question had no answer. */}
            {answer.summary_note && (answer.summary || prep?.route !== 'rules') && <p className="hint" role="status">{T(answer.summary_note.template, answer.summary_note.params)}</p>}
            {/* The passages: numbered for the summary's [Pn] links. For a rule question without a
                summary they add nothing to the card, so they are left out. */}
            {(answer.summary || prep?.route !== 'rules') && <SourceList T={T} citations={answer.citations} idPrefix={prefix} />}
            {prep?.outgoing_text && (
              <details className="sent">
                <summary>{T('assistant_sent_title', { n: prep.redactions?.length ?? 0 })}</summary>
                {prep.layers && prep.layers.length > 0 && <Layers T={T} layers={prep.layers} />}
                <pre className="outgoing">{highlight(prep.outgoing_text, prep.redactions ?? [], T('assistant_redaction'))}</pre>
              </details>
            )}
          </div>
        )}
        {turn.error && <p className="error" role="alert">{T('ui_api_error')} ({turn.error})</p>}
      </div>
    </div>
  )
}

/** Rows of Impfplan Tabelle 5 (assistant/risk_table.yaml). The condition is the table's own
 * wording (German, verbatim); the vaccinations are template ids. "*": the table's "×*". */
function RiskRows({ T, rows, sources }: { T: T; rows: RiskRow[]; sources: Citation[] }) {
  const stage = rows.some((r) => (r.stage ?? []).length > 0)
  return (
    <div className="risk-rows">
      <ul>
        {rows.map((r) => (
          <li key={r.id}>
            <q lang="de">{r.citation.quote}</q>:{' '}
            <strong>{r.vaccines.map((v) => T(`risk_col_${v}`) + ((r.stage ?? []).includes(v) ? '*' : '')
              + (r.footnote && v === 'hepatitis_a' ? '¹' : '')).join(', ')}</strong>
            {r.footnote && <span className="hint"> ({r.footnote.quote})</span>}
          </li>
        ))}
      </ul>
      {stage && <p className="hint">{T('risk_stage_note')}</p>}
      <SourceList T={T} citations={[...sources, ...rows.map((r) => r.citation)]} />
    </div>
  )
}

interface RuleProps {
  T: T
  initial: VaccineAnswer[]
  canton: string
  facts: PatientFacts | null
  today: string
  /** "Welche Impfungen braucht eine 65-Jährige?": the cards are for this example person (age, no
   * documented vaccinations), not the session's patient. Nothing is asked into the session. */
  example: PatientFacts | null
  onAnswer: (fact: string, value: 'yes' | 'no') => void
  onShowResults: (() => void) | null
}

/** The engine's cards for the vaccines asked about. When the session's facts change (e.g. a
 * yes / no given here), the engine is asked again, so the cards always match the session. An
 * open fact is asked right here; the answer goes into the session (the main card sees it too).
 * Example cards are evaluated with the example's facts and only say what they depend on. */
function RuleAnswers({ T, initial, canton, facts: session, today, example, onAnswer, onShowResults }: RuleProps) {
  const facts = example ?? session
  const [answers, setAnswers] = useState(initial)
  const [versions, setVersions] = useState('')
  const [open, setOpen] = useState<Set<string>>(new Set())
  const vaccines = initial.map((a) => a.vaccine)
  const key = JSON.stringify(facts)
  useEffect(() => {
    // Also on mount: the same answers as `initial`, plus the rules and data versions.
    let cancelled = false
    evaluate({ profile: { canton }, facts: facts ?? {}, vaccines, today })
      .then((r) => {
        if (cancelled) return
        setAnswers(r.answers)
        setVersions(`${T('ui_rules_version')}: ${r.rules_version} · ${T('ui_data_version')}: ${r.data_version}`)
      })
      .catch(() => { /* keep the last cards; the main screen shows API errors */ })
    return () => { cancelled = true }
    // facts are fully described by key; vaccines are fixed for this turn
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, canton, today])
  const toggle = (v: string) => setOpen((o) => { const n = new Set(o); if (n.has(v)) n.delete(v); else n.add(v); return n })
  const missing = [...new Set(answers.flatMap((a) => a.missing_facts ?? []))]
  const ask = example ? undefined : missing.find((f) => YES_NO_FACTS.has(f))
  const elsewhere = example ? [] : missing.filter((f) => !YES_NO_FACTS.has(f))
  return (
    <>
      {!example && <p>{T('assistant_rules_answer')}</p>}
      {answers.map((a) => (
        <ResultCard key={a.vaccine} T={T} answer={a} light={lightOf(a)} versions={versions} open={open.has(a.vaccine)}
          onToggle={() => toggle(a.vaccine)} onPatient={null} onReminder={null} />
      ))}
      {ask && (
        <div className="chat-question">
          <p><strong>{T('assistant_needs_fact')}</strong> {T(`fact_${ask}`)}</p>
          <div className="actions">
            <button type="button" className="primary" onClick={() => onAnswer(ask, 'yes')}>{T('yes')}</button>
            <button type="button" onClick={() => onAnswer(ask, 'no')}>{T('no')}</button>
          </div>
        </div>
      )}
      {!ask && elsewhere.length > 0 && (
        <p className="hint">{T('assistant_fact_in_entry', { facts: elsewhere.map((f) => T(`fact_${f}`)).join(', ') })}</p>
      )}
      {example && missing.length > 0 && (
        <p className="hint">{T('assistant_overview_depends', { facts: missing.map((f) => T(`fact_${f}`)).join(', ') })}</p>
      )}
      {onShowResults && !example && <div className="actions">
        <button type="button" className="link" onClick={onShowResults}>{T('assistant_show_card')}</button></div>}
    </>
  )
}

const PASSAGE_ID = 'assistant-passage-'

/** The model's summary, labelled as such. Each [Pn] jumps to passage n below. The server
 * only lets through summaries in which every sentence cites a passage that was sent. */
function Summary({ T, text, parts, score, model, general, prefix }: {
  T: T; text: string; parts: SummaryPart[]; score: number | null; model: string; general: boolean; prefix: string
}) {
  const go = (n: string) => {
    const el = document.getElementById(`${prefix}${n}`)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    el?.focus({ preventScroll: true })
  }
  // Each sentence with its [Pn] links and its agreement with the sources (computed on the server).
  const sentence = (t: string) => t.split(/(\[P\d+\])/).map((part, i) => {
    const m = /^\[P(\d+)\]$/.exec(part)
    return m
      ? <button key={i} type="button" className="link pref" aria-label={T('assistant_go_to_passage', { n: m[1] })}
          onClick={() => go(m[1])}>{part}</button>
      : <span key={i}>{part}</span>
  })
  const rows = parts.length ? parts : [{ text, score: null as number | null }]
  return (
    <div className={general ? 'summary general' : 'summary'}>
      <p className="tag">{T(general ? 'assistant_ai_general' : 'assistant_ai_summary', { model })}</p>
      {score !== null && (
        <p className={`score ${scoreClass(score)}`}>
          {T(general ? 'assistant_score_general' : 'assistant_score', { score })}
        </p>
      )}
      <p>
        {rows.map((r, i) => (
          <span key={i} className="sentence">
            {sentence(r.text)}
            {r.score !== null && <span className={`sscore ${scoreClass(r.score)}`}
              title={T('assistant_score_sentence', { score: r.score })}> {r.score} %</span>}
            {' '}
          </span>
        ))}
      </p>
    </div>
  )
}

/** green from 80 %, amber from 50 %, else red */
function scoreClass(score: number): string {
  return score >= 80 ? 'high' : score >= 50 ? 'mid' : 'low'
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
