// Booklet check and the counter questions.
import { useState } from 'react'
import { formatDate } from '../i18n'
import type { BookletRow, Decision, T } from '../types'
import { HARD_STOPS } from '../types'

interface BookletProps {
  T: T
  rows: BookletRow[]
  uploadEnabled: boolean
  onUpload: (files: File[]) => Promise<void>
  onDecide: (index: number, d: Decision) => void
  onDone: () => void
}

export function BookletScreen({ T, rows, uploadEnabled, onUpload, onDecide, onDone }: BookletProps) {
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
          <input type="file" accept="image/*" multiple capture="environment" disabled={!uploadEnabled || busy}
            onChange={(e) => upload(e.target.files)} />
        </label>
        <p className="hint">{busy ? T('booklet_reading') : T(uploadEnabled ? 'booklet_upload_hint_api' : 'booklet_upload_hint')}</p>
        {failed && <p className="error" role="alert">{T('booklet_read_error')}</p>}
      </div>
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
              <td className="muted">{T('booklet_confidence', { pct: Math.round((e.confidence ?? 1) * 100) })}</td>
              <td>
                {e.raw_text && <p className="note">{T('booklet_seen', { text: e.raw_text })}</p>}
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
