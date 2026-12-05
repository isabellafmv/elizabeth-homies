// Booklet check and the counter questions.
import { useState } from 'react'
import type { Sex } from '../demo'
import { formatDate } from '../i18n'
import { MIN_READ_CONFIDENCE } from '../lib/constants'
import { TODAY } from '../lib/light'
import type { BookletPerson } from '../api/contracts'
import { ageAt, isCertain } from '../lib/person'
import type { BookletRow, Decision, EntryForm, T } from '../types'
import { HARD_STOPS } from '../types'

interface BookletProps {
  T: T
  rows: BookletRow[]
  entry: EntryForm
  person: BookletPerson | null
  uploadEnabled: boolean
  onEntry: (e: EntryForm) => void
  onUpload: (files: File[]) => Promise<void>
  onDecide: (index: number, d: Decision) => void
  onDone: () => void
  early: string[] // safety questions to answer while the booklet is read
  facts: Record<string, string>
  onAnswer: (fact: string, value: 'yes' | 'no') => void
}

/** Age and sex: read from the booklet's first page if certain, otherwise typed in here. */
function PersonFields({ T, entry, person, onEntry }: { T: T; entry: EntryForm; person: BookletPerson | null; onEntry: (e: EntryForm) => void }) {
  const certain = person !== null && isCertain(person)
  return (
    <fieldset className="person">
      <legend>{T('booklet_person_title')}</legend>
      {certain && person?.birth_date && (
        <p className="note"><span className="tag ok">{T('booklet_person_read')}</span>{' '}
          {T('booklet_person_birth', { date: person.birth_date, age: ageAt(person.birth_date, TODAY) })}</p>
      )}
      {person && !certain && <p className="note warn-text">{T('booklet_person_unsure', { text: person.raw_text ?? '' })}</p>}
      {!person && <p className="hint">{T('booklet_person_missing')}</p>}
      <div className="person-row">
        <div className="inline">
          <label htmlFor="booklet-age" className="sr-label">{T('entry_age')}</label>
          <input id="booklet-age" type="number" inputMode="numeric" min={0} max={130} value={entry.age}
            aria-invalid={entry.error} aria-describedby="booklet-age-error"
            onChange={(e) => onEntry({ ...entry, age: e.target.value, error: false })} />
          <span className="muted">{T('entry_age_unit')}</span>
        </div>
        <div className="segmented" role="group" aria-label={T('entry_sex')}>
          {(['f', 'm', 'x'] as Sex[]).map((s) => (
            <button key={s} type="button" className={s === entry.sex ? 'active' : ''} aria-pressed={s === entry.sex}
              onClick={() => onEntry({ ...entry, sex: s })}>{T(`sex_${s}`)}</button>
          ))}
        </div>
      </div>
      {entry.error && <p className="error" id="booklet-age-error" role="alert">{T('booklet_age_needed')}</p>}
    </fieldset>
  )
}

export function BookletScreen({ T, rows, entry, person, uploadEnabled, onEntry, onUpload, onDecide, onDone, early, facts, onAnswer }: BookletProps) {
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const open = rows.filter((r) => r.decision === 'pending').length

  const upload = async (files: FileList | null) => {
    if (!files?.length) return
    setBusy(true)
    setFailed(false)
    try {
      await onUpload([...files])
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>{T('booklet_title')}</h2>
      <div className="upload">
        <label className="button">
          {T('booklet_upload')}
          <input type="file" accept="image/*,application/pdf" multiple capture="environment" disabled={!uploadEnabled || busy}
            onChange={(e) => upload(e.target.files)} />
        </label>
        <p className="hint">{busy ? T('booklet_reading') : T(uploadEnabled ? 'booklet_upload_hint_api' : 'booklet_upload_hint')}</p>
        {uploadEnabled && !busy && <p className="hint">{T('booklet_upload_order_hint')}</p>}
        {failed && <p className="error" role="alert">{T('booklet_read_error')}</p>}
      </div>
      {early.length > 0 && (
        <div className="early">
          <p className="early-title">{T(busy ? 'booklet_meanwhile' : 'booklet_meanwhile_done')}</p>
          <ul>
            {early.map((f) => (
              <li key={f}>
                <span>{T(`fact_${f}`)}</span>
                <div className="segmented" role="group">
                  {(['yes', 'no'] as const).map((v) => (
                    <button key={v} type="button" className={facts[f] === v ? 'active' : ''} aria-pressed={facts[f] === v}
                      onClick={() => onAnswer(f, v)}>{T(v)}</button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
      <PersonFields T={T} entry={entry} person={person} onEntry={onEntry} />
      <p>{T('booklet_hint')}</p>
      {rows.length === 0 && <p className="hint">{T('booklet_empty')}</p>}
      <table className="entries">
        <tbody>
          {rows.map(({ entry: e, decision }, i) => (
            <tr key={i} className={decision === 'certain' ? '' : 'uncertain'}>
              <td>{e.date ? formatDate(e.date) : <span className="error">{T('booklet_no_date')}</span>}</td>
              <td>
                <strong>{e.vaccine ? T(`vaccine_${e.vaccine}`) : T('booklet_unidentified')}</strong>
                {e.dose_no ? ` · ${T('booklet_dose', { n: e.dose_no })}` : ''}
                <br /><span className="muted">{e.product}</span>
              </td>
              <td className="muted">
                <span className={`gauge${(e.confidence ?? 1) < MIN_READ_CONFIDENCE ? ' low' : ''}`} aria-hidden="true">
                  <i style={{ width: `${Math.round((e.confidence ?? 1) * 100)}%` }} />
                </span>
                {T('booklet_confidence', { pct: Math.round((e.confidence ?? 1) * 100) })}
              </td>
              <td>
                {e.raw_text && <p className="note">{T('booklet_seen', { text: e.raw_text })}</p>}
                {(e.flags?.length ?? 0) > 0 && (
                  <p className="flags">{e.flags?.map((f) => <span key={f} className="tag warn">{T(`booklet_flag_${f}`)}</span>)}</p>
                )}
                {decision === 'pending' && (
                  <div className="actions">
                    <button type="button" className="ok" onClick={() => onDecide(i, 'confirmed')}>{T('booklet_confirm')}</button>
                    <button type="button" onClick={() => onDecide(i, 'rejected')}>{T('booklet_reject')}</button>
                  </div>
                )}
                {(decision === 'confirmed' || decision === 'rejected') && (
                  <div className="actions">
                    <span className={`tag ${decision === 'confirmed' ? 'ok' : 'no'}`}>
                      {T(decision === 'confirmed' ? 'booklet_confirmed' : 'booklet_rejected')}
                    </span>
                    <button type="button" className="link" onClick={() => onDecide(i, 'pending')}>{T('booklet_undo')}</button>
                  </div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="footer">
        {open ? <span className="muted">{T('booklet_todo', { n: open })}</span> : <span />}
        <button type="button" className="primary" disabled={open > 0} onClick={onDone}>{T('booklet_done')}</button>
      </div>
    </section>
  )
}

interface QuestionProps {
  T: T
  fact: string | null // null while the engine is answering
  number: number
  onAnswer: (fact: string, value: 'yes' | 'no') => void
}

/** One question at a time: only facts the engine still needs, hard stops first. */
export function QuestionScreen({ T, fact, number, onAnswer }: QuestionProps) {
  if (!fact) return <section className="card question"><p className="muted">{T('ui_loading')}</p></section>
  return (
    <section className="card question">
      <p className="muted">{T('question_progress', { n: number })}</p>
      {HARD_STOPS.includes(fact) && <span className="tag no">{T('hard_stop_badge')}</span>}
      <h2>{T(`fact_${fact}`)}</h2>
      <div className="answers">
        <button type="button" className="big" onClick={() => onAnswer(fact, 'yes')}>{T('yes')}</button>
        <button type="button" className="big" onClick={() => onAnswer(fact, 'no')}>{T('no')}</button>
      </div>
    </section>
  )
}
