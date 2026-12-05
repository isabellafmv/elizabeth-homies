// Pharmacy setup (canton, once), the start screen and the counter entry form.
import type { Vaccine } from '../api/contracts'
import { DEMO_CASES, type DemoCase, type Sex } from '../demo'
import { CANTONS, VACCINES } from '../lib/constants'
import RotatingText from './reactbits/RotatingText'
import type { EntryForm, T } from '../types'



interface SetupProps { T: T; canton: string | null; branch: string; onBranch: (b: string) => void; onCanton: (c: string) => void }

export function SetupScreen({ T, canton, branch, onBranch, onCanton }: SetupProps) {
  return (
    <section className="card">
      <h2>{T('setup_title')}</h2>
      <label htmlFor="canton">{T('setup_canton')}</label>
      <select id="canton" value={canton ?? ''} onChange={(e) => onCanton(e.target.value)}>
        <option value="" disabled>—</option>
        {CANTONS.map((c) => <option key={c} value={c}>{c}</option>)}
      </select>
      <p className="hint">{T('setup_hint')}</p>
      <label htmlFor="branch">{T('setup_branch')}</label>
      <input id="branch" type="text" value={branch} maxLength={60} autoComplete="off" onChange={(e) => onBranch(e.target.value)} />
      <p className="hint">{T('setup_branch_hint')}</p>
    </section>
  )
}

export function StartScreen({ T, onManual, onDemo }: { T: T; onManual: () => void; onDemo: (c: DemoCase) => void }) {
  return (
    <section className="card">
      <div className="hero">
        <div className="ribbon" aria-hidden="true"><span /><span /><span /></div>
        <p className="kicker">{T('start_kicker')}</p>
        <h2 className="display">
          <RotatingText texts={VACCINES.map((v) => T(`short_${v}`))} effect="blur" rotationInterval={2200}
            splitBy="words" mainClassName="rotating" />
        </h2>
        <p className="lead2"><b>{T('start_lead')}</b> {T('start_lead_more')}</p>
        <button type="button" className="primary big" onClick={onManual}>{T('start_manual')}</button>
      </div>
      <h3 className="spaced">{T('start_demo')}</h3>
      <ul className="cases">
        {DEMO_CASES.map((c) => (
          <li key={c.id}>
            <button type="button" className="case" onClick={() => onDemo(c)}>
              <span className="case-canton">{c.canton}</span>
              <span className="case-title">{T(c.titleKey)}</span>
              <span className="case-go" aria-hidden="true">→</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

interface EntryProps {
  T: T
  entry: EntryForm
  onChange: (e: EntryForm) => void
  onSubmit: (booklet: boolean) => void
}

export function EntryScreen({ T, entry, onChange, onSubmit }: EntryProps) {
  const toggle = (v: Vaccine) => onChange({
    ...entry,
    vaccines: entry.vaccines.includes(v) ? entry.vaccines.filter((x) => x !== v) : [...entry.vaccines, v],
  })
  return (
    <section className="card entry">
      <h2>{T('entry_title')}</h2>
      <form onSubmit={(e) => { e.preventDefault(); onSubmit(false) }}>
        <div>
          <label htmlFor="age">{T('entry_age')}</label>
          <div className="inline">
            <input id="age" type="number" inputMode="numeric" min={0} max={130} autoFocus value={entry.age}
              aria-invalid={entry.error} aria-describedby="age-error"
              onChange={(e) => onChange({ ...entry, age: e.target.value, error: false })} />
            <span className="muted">{T('entry_age_unit')}</span>
          </div>
          {entry.error && <p className="error" id="age-error" role="alert">{T('entry_age_invalid')}</p>}
          <p className="hint">{T('entry_age_hint_booklet')}</p>
        </div>

        <fieldset>
          <legend>{T('entry_sex')}</legend>
          <div className="segmented">
            {(['f', 'm', 'x'] as Sex[]).map((s) => (
              <button key={s} type="button" className={s === entry.sex ? 'active' : ''} aria-pressed={s === entry.sex}
                onClick={() => onChange({ ...entry, sex: s })}>{T(`sex_${s}`)}</button>
            ))}
          </div>
          <p className="hint">{T('entry_sex_hint')}</p>
        </fieldset>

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

        <fieldset>
          <legend>{T('entry_booklet')}</legend>
          <div className="answers">
            <button type="button" className="big" onClick={() => onSubmit(true)}>{T('entry_booklet_yes')}</button>
            <button type="submit" className="big primary">{T('entry_booklet_no')}</button>
          </div>
          <p className="hint">{T('entry_booklet_no_hint')}</p>
        </fieldset>
      </form>
    </section>
  )
}
