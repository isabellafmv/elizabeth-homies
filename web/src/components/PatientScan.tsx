// Patient self-scan: the patient photographs their own booklet and sees, in plain words,
// what it says, when the next vaccination is due, and whether to see the pharmacist.
// welcome -> camera -> reading -> (age, if the booklet didn't give it) -> result.
// The engine decides every status and date (no questions are asked here: an open health
// question means "see us", lib/consult.ts). Hygi, the snake, guides through every step.
// Nothing is stored: photos and answers live in this component's state only, "Done" or
// 3 minutes without a touch on the result drops them. The name is never shown.
import { useEffect, useMemo, useRef, useState } from 'react'
import { evaluate, readBooklet } from '../api/client'
import type { BookletPerson, EvaluateResponse, HistoryEntry } from '../api/contracts'
import type { Lang } from '../i18n'
import { MIN_READ_CONFIDENCE, VACCINES } from '../lib/constants'
import { bookletSays, consultOf, DUE_NOW, type ScanRow } from '../lib/consult'
import { TODAY } from '../lib/light'
import { ageAt, isCertain, validAge } from '../lib/person'
import { reminderFor, upcomingDate } from '../lib/reminder'
import type { Screen, T } from '../types'
import { CameraCapture } from './CameraCapture'
import { Companion } from './Companion'

type Stage = 'welcome' | 'camera' | 'reading' | 'age' | 'result' | 'failed'
const STAGE_SCREEN: Record<Stage, Screen> = {
  welcome: 'p_welcome', camera: 'p_camera', reading: 'p_reading', age: 'p_age', result: 'p_result', failed: 'p_failed',
}
const IDLE_MS = 3 * 60 * 1000

/** Same rule as the counter flow (demo.ts needsConfirmation): a sure read, nothing flagged. */
const certain = (e: HistoryEntry): boolean =>
  e.vaccine != null && e.date != null && (e.confidence ?? 1) >= MIN_READ_CONFIDENCE && (e.flags?.length ?? 0) === 0

interface Props {
  T: T
  lang: Lang
  canton: string
  /** Rehearsal (?mode=patient&case=rochat): this booklet instead of the camera. */
  demoBooklet: { person: BookletPerson | null; entries: HistoryEntry[] } | null
  /** Rehearsal (&skip=1 with a demo booklet): start reading at once. */
  autoStart?: boolean
  onPharmacist: () => void
}

export function PatientScan({ T, lang, canton, demoBooklet, autoStart = false, onPharmacist }: Props) {
  const [stage, setStage] = useState<Stage>(autoStart && demoBooklet ? 'reading' : 'welcome')
  const [rows, setRows] = useState<ScanRow[]>([])
  const [person, setPerson] = useState<BookletPerson | null>(null)
  const [age, setAge] = useState('')
  const [res, setRes] = useState<EvaluateResponse | null>(null)
  const [error, setError] = useState(false)

  const reset = () => {
    setStage('welcome'); setRows([]); setPerson(null); setAge(''); setRes(null); setError(false)
  }

  // The booklet's birth date, only from a certain read; else the age the patient types.
  const birth = isCertain(person) && person?.birth_date ? person.birth_date : null
  const ageNow = birth ? String(ageAt(birth, TODAY)) : age
  const sex = isCertain(person) && person?.sex ? person.sex : 'unknown'

  const read = async (files: File[]) => {
    setStage('reading')
    try {
      const got = demoBooklet
        ? await new Promise<typeof demoBooklet>((ok) => setTimeout(() => ok(demoBooklet), 2500))
        : await readBooklet(files)
      setRows(got.entries.map((entry) => ({ entry, certain: certain(entry) })))
      setPerson(got.person)
      const sure = isCertain(got.person) && got.person?.birth_date
      setStage(got.entries.length === 0 ? 'failed' : sure ? 'result' : 'age')
    } catch {
      setStage('failed')
    }
  }

  // Rehearsal: the demo booklet is read straight away (stage starts at 'reading').
  const started = useRef(false)
  useEffect(() => {
    if (!autoStart || !demoBooklet || started.current) return
    started.current = true
    void read([])
    // once, at mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Ask the engine once the booklet (and the age) are there. The language is not part of
  // the answer, so switching it does not ask again.
  const key = stage === 'result' && validAge(ageNow) ? JSON.stringify({ rows, ageNow, birth, sex, canton }) : null
  useEffect(() => {
    if (!key) return
    let cancelled = false
    evaluate({
      profile: { canton, language: lang },
      facts: { has_record: 'yes', age: Number(ageNow), birth_date: birth, sex, history: rows.map((r) => r.entry) },
      vaccines: null,
      today: TODAY,
    }).then((data) => { if (!cancelled) setRes(data) }).catch(() => { if (!cancelled) setError(true) })
    return () => { cancelled = true }
    // the request is fully described by key; lang only picks the language of the answer's texts
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  // On the result: 3 minutes without a touch and everything is dropped (shared tablet).
  const idle = useRef<number | null>(null)
  useEffect(() => {
    if (stage !== 'result') return
    const arm = () => {
      if (idle.current) window.clearTimeout(idle.current)
      idle.current = window.setTimeout(reset, IDLE_MS)
    }
    arm()
    const events = ['pointerdown', 'keydown', 'scroll'] as const
    events.forEach((e) => window.addEventListener(e, arm, { passive: true }))
    return () => {
      if (idle.current) window.clearTimeout(idle.current)
      events.forEach((e) => window.removeEventListener(e, arm))
    }
  }, [stage])

  let body
  if (stage === 'welcome') {
    body = (
      <section className="card pscan-welcome">
        <p className="kicker">{T('ps_kicker')}</p>
        <h2 className="display">{T('ps_title')}</h2>
        <p className="lead2">{T('ps_lead')}</p>
        <ol className="pscan-steps">
          <li>{T('ps_step_photo')}</li>
          <li>{T('ps_step_read')}</li>
          <li>{T('ps_step_answer')}</li>
        </ol>
        <div className="answers">
          <button type="button" className="primary big" onClick={() => (demoBooklet ? void read([]) : setStage('camera'))}>
            {T('ps_start')}
          </button>
        </div>
        <p className="hint">{T('ps_privacy')}</p>
        <button type="button" className="link pscan-staff" onClick={onPharmacist}>{T('ps_staff')}</button>
      </section>
    )
  } else if (stage === 'camera') {
    body = (
      <section className="card">
        <h2>{T('ps_camera_title')}</h2>
        <p className="hint">{T('ps_camera_hint')}</p>
        <CameraCapture T={T} onDone={(files) => void read(files)} onCancel={() => setStage('welcome')} />
        <label className="button pscan-upload">
          {T('ps_upload')}
          <input type="file" accept="image/*,application/pdf" multiple
            onChange={(e) => { if (e.target.files?.length) void read([...e.target.files]) }} />
        </label>
      </section>
    )
  } else if (stage === 'reading') {
    body = (
      <section className="card pscan-reading" aria-busy="true">
        <div className="pscan-scanline" aria-hidden="true"><span /></div>
        <h2>{T('ps_reading')}</h2>
        <p className="hint">{T('ps_reading_hint')}</p>
      </section>
    )
  } else if (stage === 'age') {
    const bad = age !== '' && !validAge(age)
    body = (
      <section className="card question">
        <h2>{T('ps_age_title')}</h2>
        <p className="hint">{T('ps_age_hint')}</p>
        <input type="number" inputMode="numeric" min={0} max={130} className="pscan-age" value={age} autoFocus
          aria-invalid={bad} aria-label={T('ps_age_title')} onChange={(e) => setAge(e.target.value)} />
        {bad && <p className="error">{T('ps_age_error')}</p>}
        <div className="footer">
          <span />
          <button type="button" className="primary big" disabled={!validAge(age)} onClick={() => setStage('result')}>{T('ps_age_done')}</button>
        </div>
      </section>
    )
  } else if (stage === 'failed') {
    body = (
      <section className="card pscan-verdict consult">
        <h2>{T('ps_failed_title')}</h2>
        <p>{T('ps_failed_text')}</p>
        <div className="answers">
          <button type="button" className="primary big" onClick={() => setStage('camera')}>{T('ps_again')}</button>
          <button type="button" className="big" onClick={reset}>{T('ps_done')}</button>
        </div>
      </section>
    )
  } else {
    body = <Result T={T} res={res} error={error} rows={rows} ageKnown={validAge(ageNow)} onDone={reset} />
  }

  return (
    <div className="pscan">
      {body}
      <Companion T={T} screen={STAGE_SCREEN[stage]} step={stage} />
    </div>
  )
}

function Result({ T, res, error, rows, ageKnown, onDone }: {
  T: T; res: EvaluateResponse | null; error: boolean; rows: ScanRow[]; ageKnown: boolean; onDone: () => void
}) {
  const c = useMemo(() => (res ? consultOf(res.answers, rows, ageKnown, TODAY) : null), [res, rows, ageKnown])
  if (error) return <section className="card"><p className="error" role="alert">{T('ui_api_error')}</p>
    <button type="button" className="big" onClick={onDone}>{T('ps_done')}</button></section>
  if (!res || !c) return <section className="card pscan-reading"><p className="muted">{T('ui_loading')}</p></section>

  const next = c.upcoming[0]
  const nextAnswer = next ? res.answers.find((a) => a.vaccine === next.vaccine) : undefined
  const ics = nextAnswer ? reminderFor(T, nextAnswer) : null
  const byVaccine = new Map(res.answers.map((a) => [a.vaccine, a]))

  return (
    <section className="pscan-result">
      <div className={`card pscan-verdict ${c.verdict}`} role="status">
        <p className="kicker">{T('ps_verdict_kicker')}</p>
        <h2>{T(`ps_verdict_${c.verdict}`)}</h2>
        {c.verdict === 'consult' && (
          <ul>
            {c.why.map((w) => (
              <li key={w}>{T(`ps_why_${w}`, { vaccines: w === 'due' ? c.due : w === 'doctor' ? c.doctor : [] })}</li>
            ))}
          </ul>
        )}
        {c.verdict === 'depends' && (<>
          <p>{T('ps_depends_lead')}</p>
          <ul>{c.openFacts.map((f) => <li key={f}>{T(`fact_${f}`)}</li>)}</ul>
          <p><b>{T('ps_depends_then')}</b></p>
        </>)}
        {c.verdict === 'none' && <p>{T('ps_none_note')}</p>}
      </div>

      {next && (
        <div className="card pscan-next">
          <p className="kicker">{T('ps_next_kicker')}</p>
          <h3>{T('ps_next', { vaccine: next.vaccine, date: next.date })}</h3>
          {c.upcoming.length > 1 && (
            <p className="hint">{T('ps_next_more', { list: c.upcoming.slice(1).map((u) => T('ps_next_item', { vaccine: u.vaccine, date: u.date })) })}</p>
          )}
          {ics && <button type="button" onClick={ics}>{T('reminder_download')}</button>}
        </div>
      )}

      <div className="card">
        <h3>{T('ps_booklet_title')}</h3>
        <ul className="pscan-list">
          {VACCINES.map((v) => {
            const a = byVaccine.get(v)
            const says = bookletSays(rows, v)
            const when = a ? upcomingDate(a) : null
            const state = !a ? null
              : a.status === 'doctor_needed' ? { key: 'ps_state_doctor', tone: 'now' }
                : DUE_NOW.has(a.status) ? { key: `pt_status_${a.status}`, tone: 'now' }
                : when ? { key: 'ps_state_next', tone: 'later' }
                  : a.status === 'info_missing' && (says.unsure || (a.reasons ?? []).some((r) => r.template === 'history_unclear'))
                    ? { key: 'ps_state_check', tone: 'now' }
                  : a.status === 'info_missing' ? { key: 'ps_state_open', tone: 'open' }
                    : { key: 'pt_status_not_due', tone: 'quiet' }
            return (
              <li key={v}>
                <span className="pscan-name">{T(`vaccine_${v}`)}</span>
                <span className="pscan-says">
                  {says.doses === 0 ? T('ps_says_none')
                    : says.last ? T('ps_says_doses', { n: says.doses, date: says.last }) : T('ps_says_doses_nodate', { n: says.doses })}
                  {says.unsure && <span className="tag warn">{T('ps_says_unsure')}</span>}
                </span>
                {state && <span className={`pscan-state ${state.tone}`}>{T(state.key, { date: when })}</span>}
              </li>
            )
          })}
        </ul>
        <p className="disclaimer">{T('ps_disclaimer')}</p>
      </div>

      <div className="answers">
        <button type="button" className="primary big" onClick={onDone}>{T('ps_done')}</button>
      </div>
      <p className="hint">{T('ps_done_hint')}</p>
    </section>
  )
}
