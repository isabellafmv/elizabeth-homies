import { formatDate, LANGS, type Lang } from '../i18n'
import { TODAY } from '../lib/light'
import type { T } from '../types'

interface Props {
  T: T
  lang: Lang
  canton: string | null
  branch: string // the pharmacy's name, may be empty
  onLang: (l: Lang) => void
  onCanton: () => void
  onClear: () => void
  onHome: () => void // back to the start page (ends the consultation, like clearing)
  patientMode?: boolean // patient self-scan: "Start over" instead of "Clear session"
}

export function Header({ T, lang, canton, branch, onLang, onCanton, onClear, onHome, patientMode = false }: Props) {
  return (
    <header className="top">
      <div className="brand">
        <h1 className="wordmark"><button type="button" className="home" onClick={onHome} title={T('home_label')}>Vaccine<br />Navigator</button></h1>
        <p className="sub">{T(patientMode ? 'ps_subtitle' : 'app_subtitle')}</p>
      </div>
      <div className="controls">
        {canton && (<>
          <button type="button" className="chip" onClick={onCanton} title={T('setup_title')}>
            {T('canton_label')} <b>{canton}</b>
          </button>
          <button type="button" className="chip pharmacy" onClick={onCanton} title={T('setup_title')}>
            {T('pharmacy_label')} {branch.trim() ? <b>{branch.trim()}</b> : <b className="empty">{T('pharmacy_add')}</b>}
          </button>
        </>)}
        <span className="chip">{T('today_label')} <b>{formatDate(TODAY)}</b></span>
        <div className="lang" role="group">
          {LANGS.map((l) => (
            <button key={l} type="button" className={l === lang ? 'active' : ''} aria-pressed={l === lang} onClick={() => onLang(l)}>
              {l.toUpperCase()}
            </button>
          ))}
        </div>
        <button type="button" className="danger" onClick={onClear}>{T(patientMode ? 'ps_restart' : 'clear_session')}</button>
      </div>
    </header>
  )
}
