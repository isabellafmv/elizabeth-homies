import { useEffect, useState } from 'react'
import { formatDate, LANGS, type Lang } from '../i18n'
import { TODAY } from '../lib/light'
import type { T } from '../types'

interface Props {
  T: T
  lang: Lang
  canton: string | null
  timerStart: number | null
  timerStop: number | null
  onLang: (l: Lang) => void
  onCanton: () => void
  onClear: () => void
  onHome: () => void // back to the start page (ends the consultation, like clearing)
}

export function Header({ T, lang, canton, timerStart, timerStop, onLang, onCanton, onClear, onHome }: Props) {
  return (
    <header className="top">
      <div className="brand">
        <h1 className="wordmark"><button type="button" className="home" onClick={onHome} title={T('home_label')}>Vaccine<br />Navigator</button></h1>
        <p className="sub">{T('app_subtitle')}</p>
      </div>
      <div className="controls">
        {canton && (
          <button type="button" className="chip" onClick={onCanton} title={T('setup_title')}>
            {T('canton_label')} <b>{canton}</b>
          </button>
        )}
        <span className="chip">{T('today_label')} <b>{formatDate(TODAY)}</b></span>
        <div className="lang" role="group">
          {LANGS.map((l) => (
            <button key={l} type="button" className={l === lang ? 'active' : ''} aria-pressed={l === lang} onClick={() => onLang(l)}>
              {l.toUpperCase()}
            </button>
          ))}
        </div>
        {timerStart !== null && <Timer T={T} start={timerStart} stop={timerStop} />}
        <button type="button" className="danger" onClick={onClear}>{T('clear_session')}</button>
      </div>
    </header>
  )
}

/** Visible answer time: green under 30 s, amber under 60 s, red after. */
function Timer({ T, start, stop }: { T: T; start: number; stop: number | null }) {
  const [now, setNow] = useState(() => performance.now())
  useEffect(() => {
    if (stop !== null) return
    const id = setInterval(() => setNow(performance.now()), 100)
    return () => clearInterval(id)
  }, [stop])
  const s = ((stop ?? now) - start) / 1000
  const level = s < 30 ? 'ok' : s < 60 ? 'warn' : 'late'
  return (
    <span className={`timer${stop === null ? ' running' : ''}`} data-level={level} id="timer">
      {T('timer_label')}: {Math.max(0, s).toFixed(1)} s
    </span>
  )
}
