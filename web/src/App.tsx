import { useState } from 'react'
import { evaluate } from './api/client'
import type { EvaluateResponse, PatientFacts, YesNoUnknown } from './api/contracts'
import { ResultCard } from './components/ResultCard'
import { t, type Lang } from './i18n'
import './App.css'

const CANTONS = ['AG', 'AI', 'AR', 'BE', 'BL', 'BS', 'FR', 'GE', 'GL', 'GR', 'JU', 'LU', 'NE', 'NW',
  'OW', 'SG', 'SH', 'SO', 'SZ', 'TG', 'TI', 'UR', 'VD', 'VS', 'ZG', 'ZH']
const YNU: YesNoUnknown[] = ['unknown', 'yes', 'no']
const QUESTIONS = ['has_record', 'pregnant', 'immunodeficiency'] as string[]

// Minimal end-to-end shell: pharmacy canton -> facts -> result cards.
// WP4 replaces this with the real counter flow (adaptive questions, booklet
// upload + confirm, patient 'Why?' screen, QR reminder, timer).
export default function App() {
  const [lang, setLang] = useState<Lang>('de')
  const [canton, setCanton] = useState('ZH')
  const [facts, setFacts] = useState<PatientFacts>({ age: 55 })
  const [result, setResult] = useState<EvaluateResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run = async () => {
    setError(null)
    try {
      setResult(await evaluate({ profile: { canton, language: lang }, facts }))
    } catch (e) {
      setError(String(e))
    }
  }
  // Follow-up questions come from the API (next_questions): only what a rule still needs.
  const asked = [...QUESTIONS, ...(result?.next_questions ?? []).filter((q) => q !== 'age' && !QUESTIONS.includes(q))]
  const value = (q: string) => (facts as Record<string, unknown>)[q]
  const set = (q: string, v: unknown) => setFacts({ ...facts, [q]: v })

  // 'Forget': everything lives in React state only, so clearing state clears it all.
  const clear = () => { setFacts({}); setResult(null); setError(null) }

  return (
    <main>
      <header className="bar">
        <h1>{t(lang, 'ui_title')}</h1>
        <label>{t(lang, 'ui_canton')}{' '}
          <select value={canton} onChange={(e) => setCanton(e.target.value)}>
            {CANTONS.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
        <button type="button" onClick={() => setLang(lang === 'de' ? 'fr' : 'de')}>{lang === 'de' ? 'FR' : 'DE'}</button>
        <button type="button" className="clear" onClick={clear}>{t(lang, 'ui_clear_session')}</button>
      </header>

      <section className="facts">
        <label>{t(lang, 'fact_age')}{' '}
          <input type="number" min={0} max={130} value={facts.age ?? ''}
            onChange={(e) => setFacts({ ...facts, age: e.target.value === '' ? null : Number(e.target.value) })} />
        </label>
        {asked.map((q) => q === 'birth_date' ? (
          <label key={q}>{t(lang, `fact_${q}`)}{' '}
            <input type="date" value={String(value(q) ?? '')}
              onChange={(e) => set(q, e.target.value === '' ? null : e.target.value)} />
          </label>
        ) : (
          <label key={q}>{t(lang, `fact_${q}`)}{' '}
            <select value={String(value(q) ?? 'unknown')} onChange={(e) => set(q, e.target.value as YesNoUnknown)}>
              {YNU.map((v) => <option key={v} value={v}>{t(lang, `ynu_${v}`)}</option>)}
            </select>
          </label>
        ))}
        <button type="button" onClick={run}>{t(lang, 'ui_check')}</button>
      </section>

      {error && <p className="error">{error}</p>}
      {result && (
        <section className="results">
          {result.answers.map((a) => <ResultCard key={a.vaccine} answer={a} lang={lang} />)}
          {(result.coadministration ?? []).map((n) => (
            <p key={n.vaccines.join('+')} className="coadmin">
              {n.vaccines.map((v) => t(lang, `vaccine_${v}`)).join(' + ')}: {t(lang, n.reason.template, n.reason.params)}
            </p>
          ))}
          <p className="version">{t(lang, 'ui_rules_version')}: {result.rules_version}</p>
        </section>
      )}
    </main>
  )
}
