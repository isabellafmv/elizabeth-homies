// The consultation: booklet scan (1), questions while it is read (2, the age among them if the
// booklet doesn't give it), booklet check and details (3).
import { useState } from 'react'
import { ReaderOutput } from './ReaderOutput'
import { cameraAvailable } from '../lib/capture'
import { CameraCapture } from './CameraCapture'
import type { Vaccine } from '../api/contracts'
import type { Sex } from '../demo'
import { formatDate } from '../i18n'
import { MIN_READ_CONFIDENCE, VACCINES } from '../lib/constants'
import { TODAY } from '../lib/light'
import type { BookletPerson } from '../api/contracts'
import { ageAt, isCertain, validAge } from '../lib/person'
import type { BookletRow, Decision, EntryForm, T } from '../types'
import { HARD_STOPS } from '../types'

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

/** Step 1: is there a booklet? With one, the photos are chosen here and read in the
 *  background while the questions are asked (step 2). */
export function ScanScreen({ T, uploadEnabled, onScan, onNo }: {
  T: T
  uploadEnabled: boolean
  onScan: (files: File[]) => void
  onNo: () => void
}) {
  const [camera, setCamera] = useState(false)
  if (camera) {
    return (
      <section className="card">
        <h2>{T('entry_booklet')}</h2>
        <CameraCapture T={T} onDone={(files) => { setCamera(false); onScan(files) }} onCancel={() => setCamera(false)} />
      </section>
    )
  }
  return (
    <section className="card">
      <h2>{T('entry_booklet')}</h2>
      <div className="answers upload">
        {uploadEnabled ? (
          <label className="button big">
            {T('entry_booklet_yes')}
            <input type="file" accept="image/*,application/pdf" multiple capture="environment"
              onChange={(e) => { if (e.target.files?.length) onScan([...e.target.files]) }} />
          </label>
        ) : <button type="button" className="big" onClick={() => onScan([])}>{T('entry_booklet_yes')}</button>}
        {uploadEnabled && cameraAvailable() && (
          <button type="button" className="big" onClick={() => setCamera(true)}>{T('camera_open')}</button>
        )}
        <button type="button" className="big primary" onClick={onNo}>{T('entry_booklet_no')}</button>
      </div>
      <p className="hint">{T(uploadEnabled ? 'booklet_upload_order_hint' : 'booklet_upload_hint')}</p>
      <p className="hint">{T('entry_booklet_no_hint')}</p>
    </section>
  )
}

interface DetailsProps {
  T: T
  rows: BookletRow[]
  entry: EntryForm
  person: BookletPerson | null
  hasBooklet: boolean
  reading: boolean
  waitForRead: boolean // second visit: only the booklet check is left, it needs the rows
  readFailed: boolean
  onEntry: (e: EntryForm) => void
  onDecide: (index: number, d: Decision) => void
  onEdit: (index: number, fix: { date: string | null; vaccine: Vaccine | null }) => void
  onDone: () => void
}

// Reader flags that point at one field: shown in that cell as "check date" / "check vaccine".
// "needs_review" is the older, field-less flag (recorded cases): it marks both.
const DATE_FLAGS = ['review_date', 'needs_review', 'year_only', 'implausible_date']
const VACCINE_FLAGS = ['review_vaccine', 'needs_review', 'unknown_product']
const REVIEW = ['review_date', 'review_vaccine', 'needs_review']
/** Text ids for one cell: "check date" for a doubted read (only while the row is open),
 *  the flag's own text otherwise ("year only"). */
const tagsFor = (flags: string[], field: string[], check: string, open: boolean): string[] =>
  [...new Set(flags.filter((f) => field.includes(f) && (open || !REVIEW.includes(f)))
    .map((f) => (REVIEW.includes(f) ? check : `booklet_flag_${f}`)))]

/** The patient view's reading animation (a scanner line over a page, PatientScan.tsx);
 *  small next to a note while questions are asked, full size while the check waits. */
function ScanLine({ mini = false }: { mini?: boolean }) {
  return <div className={`pscan-scanline${mini ? ' mini' : ''}`} aria-hidden="true"><span /></div>
}

/** The pharmacist types the value from the booklet: date and vaccine of one row. */
function RowEditor({ T, date, vaccine, onSave, onCancel }: {
  T: T; date: string | null; vaccine: Vaccine | null
  onSave: (fix: { date: string | null; vaccine: Vaccine | null }) => void; onCancel: () => void
}) {
  const [d, setD] = useState(date ?? '')
  const [v, setV] = useState<string>(vaccine ?? '')
  return (
    <div className="row-editor">
      <label>{T('booklet_edit_date')}
        <input type="date" value={d} max={TODAY} onChange={(e) => setD(e.target.value)} />
      </label>
      <label>{T('col_vaccine')}
        <select value={v} onChange={(e) => setV(e.target.value)}>
          <option value="">{T('booklet_unidentified')}</option>
          {VACCINES.map((x) => <option key={x} value={x}>{T(`vaccine_${x}`)}</option>)}
        </select>
      </label>
      <div className="actions">
        <button type="button" className="ok" onClick={() => onSave({ date: d || null, vaccine: (v || null) as Vaccine | null })}>{T('booklet_save')}</button>
        <button type="button" onClick={onCancel}>{T('booklet_cancel')}</button>
      </div>
    </div>
  )
}

/** Step 3: age and sex (from the booklet if certain, else typed in), the vaccines wanted,
 *  and the booklet entries the reader was unsure about. */
export function DetailsScreen({ T, rows, entry, person, hasBooklet, reading, waitForRead, readFailed, onEntry, onDecide, onEdit, onDone }: DetailsProps) {
  const open = rows.filter((r) => r.decision === 'pending').length
  const [editing, setEditing] = useState<number | null>(null)
  const toggle = (v: Vaccine) => onEntry({
    ...entry,
    vaccines: entry.vaccines.includes(v) ? entry.vaccines.filter((x) => x !== v) : [...entry.vaccines, v],
  })
  return (
    <section className="card entry">
      <h2>{T('guide_step_entry')}</h2>
      <PersonFields T={T} entry={entry} person={person} onEntry={onEntry} />
      <fieldset>
        <legend>{T('entry_requested')}</legend>
        <div className="chips">
          {VACCINES.map((v) => (
            <button key={v} type="button" className={entry.vaccines.includes(v) ? 'active' : ''}
              aria-pressed={entry.vaccines.includes(v)} onClick={() => toggle(v)}>{T(`vaccine_${v}`)}</button>
          ))}
        </div>
        <p className="hint">{T('entry_requested_hint')}</p>
      </fieldset>
      {hasBooklet && (
        <>
          <h3 className="spaced">{T('booklet_title')}</h3>
          {reading && (
            <div className={waitForRead ? 'reading-wait' : 'reading-note'}>
              <ScanLine mini={!waitForRead} />
              <p className="hint">{T(waitForRead ? 'booklet_reading' : 'booklet_reading_continue')}</p>
            </div>
          )}
          {readFailed && <p className="error" role="alert">{T('booklet_read_error')}</p>}
          {!reading && <p>{T('booklet_hint')}</p>}
          {!reading && rows.length === 0 && <p className="hint">{T('booklet_empty')}</p>}
          {!reading && <ReaderOutput T={T} rows={rows} person={person} />}
          <table className="entries">
            <tbody>
              {rows.map(({ entry: e, decision, original }, i) => {
                const flags = e.flags ?? []
                // Open rows show which field to check; once confirmed or typed in, the outline goes.
                const open = decision === 'pending'
                const dateTags = tagsFor(flags, DATE_FLAGS, 'booklet_check_date', open)
                const vaccineTags = tagsFor(flags, VACCINE_FLAGS, 'booklet_check_vaccine', open)
                const other = flags.filter((f) => !DATE_FLAGS.includes(f) && !VACCINE_FLAGS.includes(f))
                return (
                <tr key={i} className={decision === 'certain' ? '' : 'uncertain'}>
                  <td className={open && dateTags.length ? 'check' : undefined}>
                    {e.date ? formatDate(e.date) : <span className="error">{T('booklet_no_date')}</span>}
                    {dateTags.map((k) => <span key={k} className="tag warn field">{T(k)}</span>)}
                  </td>
                  <td className={open && vaccineTags.length ? 'check' : undefined}>
                    <strong>{e.vaccine ? T(`vaccine_${e.vaccine}`) : T('booklet_unidentified')}</strong>
                    {e.dose_no ? ` · ${T('booklet_dose', { n: e.dose_no })}` : ''}
                    <br /><span className="muted">{e.product}</span>
                    {vaccineTags.map((k) => <span key={k} className="tag warn field">{T(k)}</span>)}
                  </td>
                  <td className="muted">
                    <span className={`gauge${(e.confidence ?? 1) < MIN_READ_CONFIDENCE ? ' low' : ''}`} aria-hidden="true">
                      <i style={{ width: `${Math.round((e.confidence ?? 1) * 100)}%` }} />
                    </span>
                    {T('booklet_confidence', { pct: Math.round((e.confidence ?? 1) * 100) })}
                  </td>
                  <td>
                    {e.raw_text && <p className="note">{T('booklet_seen', { text: e.raw_text })}</p>}
                    {other.length > 0 && (
                      <p className="flags">{other.map((f) => <span key={f} className="tag warn">{T(`booklet_flag_${f}`)}</span>)}</p>
                    )}
                    {editing === i ? (
                      <RowEditor T={T} date={e.date ?? null} vaccine={e.vaccine ?? null}
                        onSave={(fix) => { onEdit(i, fix); setEditing(null) }} onCancel={() => setEditing(null)} />
                    ) : (
                      <>
                        {decision === 'pending' && (
                          <div className="actions">
                            <button type="button" className="ok" onClick={() => onDecide(i, 'confirmed')}>{T('booklet_confirm')}</button>
                            <button type="button" onClick={() => setEditing(i)}>{T('booklet_edit')}</button>
                            <button type="button" onClick={() => onDecide(i, 'rejected')}>{T('booklet_reject')}</button>
                          </div>
                        )}
                        {(decision === 'confirmed' || decision === 'rejected') && (
                          <div className="actions">
                            <span className={`tag ${decision === 'confirmed' ? 'ok' : 'no'}`}>
                              {T(original ? 'booklet_edited' : decision === 'confirmed' ? 'booklet_confirmed' : 'booklet_rejected')}
                            </span>
                            <button type="button" className="link" onClick={() => onDecide(i, 'pending')}>{T('booklet_undo')}</button>
                          </div>
                        )}
                        {decision === 'certain' && (
                          <div className="actions">
                            <button type="button" className="link" onClick={() => setEditing(i)}>{T('booklet_edit')}</button>
                          </div>
                        )}
                      </>
                    )}
                  </td>
                </tr>
                )
              })}
            </tbody>
          </table>
        </>
      )}
      <div className="footer">
        {open ? <span className="muted">{T('booklet_todo', { n: open })}</span> : <span />}
        <button type="button" className="primary" disabled={open > 0 || waitForRead} onClick={onDone}>{T('booklet_done')}</button>
      </div>
    </section>
  )
}

/** Step 2, when the next questions depend on the age: typed in here, unless the booklet's
 *  first page gives it with certainty (still being read: it may fill in by itself).
 *  Kept local until "Continue", so typing doesn't re-ask the engine at each key. */
export function AgeQuestion({ T, entry, person, reading, onDone }: {
  T: T; entry: EntryForm; person: BookletPerson | null; reading: boolean; onDone: (e: EntryForm) => void
}) {
  const [draft, setDraft] = useState(entry)
  const done = () => (validAge(draft.age) ? onDone({ ...draft, error: false }) : setDraft({ ...draft, error: true }))
  return (
    <section className="card question">
      <h2>{T('question_age')}</h2>
      {reading && <div className="reading-note"><ScanLine mini /><p className="hint">{T('question_age_reading')}</p></div>}
      <PersonFields T={T} entry={draft} person={person} onEntry={setDraft} />
      <div className="footer">
        <span />
        <button type="button" className="primary" onClick={done}>{T('setup_done')}</button>
      </div>
    </section>
  )
}

interface QuestionProps {
  T: T
  fact: string | null // null while the engine is answering
  number: number
  reading: boolean // the booklet is still being read in the background
  onAnswer: (fact: string, value: 'yes' | 'no') => void
}

/** One question at a time: only facts the engine still needs, hard stops first. */
export function QuestionScreen({ T, fact, number, reading, onAnswer }: QuestionProps) {
  if (!fact) return <section className="card question"><p className="muted">{T('ui_loading')}</p></section>
  return (
    <section className="card question">
      <p className="muted">{T('question_progress', { n: number })}</p>
      {reading && <div className="reading-note"><ScanLine mini /><p className="hint">{T('booklet_reading')}</p></div>}
      <YesNoQuestion T={T} fact={fact} onAnswer={onAnswer} />
    </section>
  )
}

/** A yes/no question: on the question screen, and (compact) for an open fact on a result card. */
export function YesNoQuestion({ T, fact, onAnswer, compact = false }: {
  T: T; fact: string; onAnswer: (fact: string, value: 'yes' | 'no') => void; compact?: boolean
}) {
  return (
    <>
      {HARD_STOPS.includes(fact) && <span className="tag no">{T('hard_stop_badge')}</span>}
      {compact ? <p className="q">{T(`fact_${fact}`)}</p> : <h2>{T(`fact_${fact}`)}</h2>}
      <div className="answers">
        <button type="button" className={compact ? undefined : 'big'} onClick={() => onAnswer(fact, 'yes')}>{T('yes')}</button>
        <button type="button" className={compact ? undefined : 'big'} onClick={() => onAnswer(fact, 'no')}>{T('no')}</button>
      </div>
    </>
  )
}
