// Pharmacy setup (canton, once) and the start screen.
import { DEMO_CASES, type DemoCase } from '../demo'
import { CANTONS, VACCINES } from '../lib/constants'
import RotatingText from './reactbits/RotatingText'
import type { T } from '../types'



interface SetupProps {
  T: T; canton: string | null; branch: string
  onBranch: (b: string) => void; onCanton: (c: string) => void; onDone: () => void
}

/** Canton and pharmacy name, then "Continue": choosing the canton alone does not move on. */
export function SetupScreen({ T, canton, branch, onBranch, onCanton, onDone }: SetupProps) {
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
      <div className="footer">
        <span />
        <button type="button" className="primary" disabled={!canton} onClick={onDone}>{T('setup_done')}</button>
      </div>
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
