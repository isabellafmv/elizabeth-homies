// Vaccine Navigator, WP4: the counter flow.
// setup (canton, once) -> start -> booklet? (photos read in the background) -> questions
// (the age too, if the booklet doesn't give it) -> details (booklet check, vaccines wanted)
// -> questions it opened -> result -> patient.
// The engine decides everything; this file only collects facts, asks what the
// engine still needs (next_questions, hard stops first) and shows the answer.
// Nothing about the patient is stored: React state only. "Clear session" drops it.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { USE_MOCK, evaluate, installedPharmacy, readBooklet } from './api/client'
import type { EvaluateRequest, EvaluateResponse, HistoryEntry, PatientFacts, Vaccine } from './api/contracts'
import { AssistantPanel } from './components/AssistantPanel'
import { AgeQuestion, DetailsScreen, QuestionScreen, ScanScreen } from './components/FlowScreens'
import { Header } from './components/Header'
import { Companion } from './components/Companion'
import { StepBar } from './components/StepBar'
import { Transition } from './components/Transition'
import { PatientScan } from './components/PatientScan'
import { PatientSheet } from './components/PatientSheet'
import { PatientScreen, ResultsScreen } from './components/ResultScreens'
import { SetupScreen, StartScreen } from './components/StartScreens'
import { DEMO_CASES, needsConfirmation, type DemoCase, type Sex } from './demo'
import { LANGS, hasTemplate, t, type Lang } from './i18n'
import { CANTONS, VACCINES } from './lib/constants'
import { TODAY } from './lib/light'
import { birthDateFor, fillFromPerson, validAge } from './lib/person'
import { freshSession, type BookletRow, type Decision, type Screen, type Session } from './types'

const restartTimer = () => ({ timerStart: performance.now(), timerStop: null })

const rowsFrom = (entries: HistoryEntry[], autoConfirm = false): BookletRow[] => entries.map((entry) => ({
  entry,
  decision: !needsConfirmation(entry) ? 'certain' : autoConfirm ? 'confirmed' : 'pending',
}))

/** A demo case as a fresh session: its canton, language, facts and booklet. */
function demoStart(c: DemoCase, skip: boolean): { session: Session; screen: Screen } {
  const rows = rowsFrom(c.booklet, skip)
  // With a booklet, age and sex come from its first page (as the reader would return them).
  const entry = c.person
    ? fillFromPerson({ age: '', sex: 'x', vaccines: c.vaccines, error: false }, c.person, TODAY)
    : { age: String(c.age), sex: c.sex, vaccines: c.vaccines, error: false }
  return {
    session: {
      ...freshSession(),
      demo: c.id,
      entry,
      facts: { has_record: c.hasRecord },
      rows,
      person: c.person,
      hasBooklet: rows.length > 0,
      autoNo: skip,
      ...restartTimer(),
    },
    screen: 'questions', // the booklet is already read: questions, then details
  }
}

// Rehearsal shortcuts: ?case=gsk|rochat|morand starts a demo case; &skip=1 confirms
// every booklet entry and answers every question "no" (screenshots, tests).
// ?canton=NE&case=manual&age=62&sex=f&want=herpes_zoster,rsv fills the entry form. &lang= sets the language.
// &sheet=1 (with skip=1) opens the patient sheet; &branch= sets the pharmacy branch name printed on it;
// &sheetlangs=de,fr prints it in those languages, one page each (components/PatientSheet.tsx).
// ?mode=patient opens the patient self-scan (components/PatientScan.tsx); with &case=rochat|morand
// it reads that demo booklet instead of the camera (rehearsal).
function fromUrl(): { lang: Lang; canton: string | null; branch: string; screen: Screen; session: Session } {
  const params = new URLSearchParams(location.search)
  const branch = params.get('branch') ?? ''
  const autoSheet = params.get('sheet') === '1'
  const lang = LANGS.find((l) => l === params.get('lang'))
  const canton = CANTONS.find((c) => c === params.get('canton')) ?? null
  const skip = params.get('skip') === '1'
  const demo = DEMO_CASES.find((c) => c.id === params.get('case'))
  if (demo) {
    const start = demoStart(demo, skip)
    return { lang: lang ?? demo.lang, canton: demo.canton, branch, screen: start.screen, session: { ...start.session, autoSheet } }
  }
  if (params.get('case') === 'manual' && canton) {
    const sex = (['f', 'm'].includes(params.get('sex') ?? '') ? params.get('sex') : 'x') as Sex
    const vaccines = (params.get('want') ?? '').split(',').filter((v): v is Vaccine => VACCINES.includes(v as Vaccine))
    return {
      lang: lang ?? 'de', canton, branch, screen: 'entry',
      session: { ...freshSession(), manual: true, autoNo: skip, autoSheet, entry: { age: params.get('age') ?? '', sex, vaccines, error: false }, ...restartTimer() },
    }
  }
  return { lang: lang ?? 'de', canton, branch, screen: canton ? 'start' : 'setup', session: freshSession() }
}

export default function App() {
  const [boot] = useState(fromUrl)
  const [patientMode, setPatientMode] = useState(() => new URLSearchParams(location.search).get('mode') === 'patient')
  const patientDemo = useMemo(() => {
    const c = DEMO_CASES.find((d) => d.id === new URLSearchParams(location.search).get('case'))
    return c && c.booklet.length ? { person: c.person ?? null, entries: c.booklet } : null
  }, [])
  const [lang, setLang] = useState<Lang>(boot.lang)
  const [canton, setCanton] = useState<string | null>(boot.canton)
  const [branch, setBranch] = useState(boot.branch) // pharmacy data, per session like the canton
  const [screen, setScreen] = useState<Screen>(boot.screen)
  const [s, setS] = useState<Session>(boot.session)
  const [res, setRes] = useState<{ key: string; data: EvaluateResponse } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [assistantOpen, setAssistantOpen] = useState(false)
  const [sessionNo, setSessionNo] = useState(0) // remounts the assistant panel on "Clear session"
  // The pharmacy set at installation, unless a link already gave the canton. A change
  // in the setup lasts until reload: nothing is stored in the browser.
  useEffect(() => {
    if (boot.canton) return
    installedPharmacy().then((p) => {
      if (!p || !CANTONS.includes(p.canton)) return
      setCanton((c) => c ?? p.canton)
      setBranch((b) => b || p.name)
      setScreen((sc) => (sc === 'setup' ? 'start' : sc))
    })
    // once, at start
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  const screenRef = useRef(screen)
  useEffect(() => { screenRef.current = screen }, [screen])
  const detailsRef = useRef(s.detailsDone)
  useEffect(() => { detailsRef.current = s.detailsDone }, [s.detailsDone])
  // The booklet rows still need a look: the details were confirmed while it was being read.
  const uncheckedRef = useRef(false)
  useEffect(() => { uncheckedRef.current = s.hasBooklet && !s.bookletChecked }, [s.hasBooklet, s.bookletChecked])

  const T = useCallback((k: string, p?: Record<string, unknown>) => t(lang, k, p), [lang])
  useEffect(() => { document.documentElement.lang = lang }, [lang])
  useEffect(() => { document.body.dataset.step = screen }, [screen])

  const patch = (p: Partial<Session>) => setS((prev) => ({ ...prev, ...p }))

  const answer = useCallback((fact: string, value: 'yes' | 'no') => setS((prev) => ({
    ...prev,
    facts: { ...prev.facts, [fact]: value },
    answered: prev.answered.includes(fact) ? prev.answered : [...prev.answered, fact],
  })), [])

  // ---- the request: everything the engine may use --------------------------
  const request = useMemo<EvaluateRequest | null>(() => {
    if (!canton) return null
    const history = s.rows
      .filter((r) => r.decision !== 'rejected')
      .map((r) => ({ ...r.entry, confirmed: r.decision === 'confirmed' || Boolean(r.entry.confirmed) }))
    const facts: PatientFacts = {
      ...s.facts,
      age: s.entry.age === '' ? null : Number(s.entry.age),
      birth_date: birthDateFor(s.entry, s.person, TODAY),
      sex: s.entry.sex === 'x' ? 'unknown' : s.entry.sex,
      history,
    }
    return { profile: { canton, language: lang }, facts, vaccines: s.entry.vaccines.length ? s.entry.vaccines : null, today: TODAY }
  }, [canton, lang, s.facts, s.entry, s.rows, s.person])

  // While the booklet is read (20-60 s a photo), the questions are asked. Not while the
  // details are typed (each key would re-ask the engine): only once they are confirmed.
  const [reading, setReading] = useState(false)
  const [readFailed, setReadFailed] = useState(false)
  const active = screen === 'questions' || screen === 'results' || screen === 'patient' || screen === 'sheet'
  // The language never changes the answer, so it isn't part of the key.
  const reqKey = active && request ? JSON.stringify({ ...request, profile: { canton } }) : null

  // Ask the engine whenever a fact changes. When the answer arrives: ask the next open
  // yes/no question; when only the age is missing, it is asked on the question screen (or
  // filled in from the booklet), so the questions that depend on it (chronic illness …) come
  // before the booklet check. With none left, the details step once, then the result.
  useEffect(() => {
    if (!reqKey || !request) return
    let cancelled = false
    evaluate(request, s.demo)
      .then((data) => {
        if (cancelled) return
        setRes({ key: reqKey, data })
        setError(null)
        const next = data.next_questions.find((f) => f !== 'age')
        if (next) {
          if (s.autoNo) answer(next, 'no')
          else if (screenRef.current !== 'questions') setScreen('questions')
        } else if (data.next_questions.includes('age') && !s.autoNo) {
          // stays on the question screen: the age card (see render)
        } else if (screenRef.current === 'questions') {
          if ((!detailsRef.current || uncheckedRef.current) && !s.autoNo) {
            setScreen('entry') // the details, or the booklet check they left for later
          } else {
            setScreen(s.autoSheet ? 'sheet' : 'results')
            setS((prev) => ({ ...prev, timerStop: prev.timerStop ?? performance.now() }))
          }
        }
      })
      .catch((e) => { if (!cancelled) setError(String(e)) })
    return () => { cancelled = true }
    // request is fully described by reqKey
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reqKey, s.demo, s.autoNo, s.autoSheet, answer])

  const fresh = res && res.key === reqKey ? res.data : null

  // ---- actions ----------------------------------------------------------------
  const clear = () => {
    setS(freshSession()); setRes(null); setError(null); setReadFailed(false); setScreen(canton ? 'start' : 'setup')
    setAssistantOpen(false); setSessionNo((n) => n + 1)
  }

  const startManual = () => {
    setS({ ...freshSession(), manual: true, ...restartTimer() })
    setReadFailed(false)
    setScreen('booklet')
  }

  // Step 1. booklet = documentation present (D03 p.3). The photos are read in the background
  // (not awaited): the questions start at once.
  const scan = (files: File[]) => {
    patch({ facts: { ...s.facts, has_record: 'yes' }, hasBooklet: true })
    if (files.length) void upload(files)
    setScreen('questions')
  }
  const noBooklet = () => {
    patch({ facts: { ...s.facts, has_record: 'no' }, hasBooklet: false })
    setScreen('questions')
  }

  const upload = async (files: File[]) => {
    setReading(true)
    setReadFailed(false)
    try {
      const { person, entries } = await readBooklet(files)
      setS((prev) => ({
        ...prev,
        rows: [...prev.rows, ...rowsFrom(entries)],
        person: person ?? prev.person,
        entry: fillFromPerson(prev.entry, person, TODAY),
      }))
    } catch {
      setReadFailed(true) // the pharmacist enters the booklet by hand in the details
    } finally {
      setReading(false)
    }
  }

  // Step 3 done: the engine is asked again; questions the age or the booklet opened come next.
  // No waiting for the booklet: confirmed while it is still read, its rows are checked once
  // the questions are through, before the result.
  const detailsDone = () => {
    if (!validAge(s.entry.age)) {
      patch({ entry: { ...s.entry, error: true } })
      return
    }
    patch({ detailsDone: true, bookletChecked: !reading })
    setScreen('questions')
  }
  // Back to "open" also undoes a hand correction: the reader's values come back.
  const decide = (i: number, d: Decision) => setS((prev) => ({
    ...prev,
    rows: prev.rows.map((r, j) => (j !== i ? r
      : d === 'pending' && r.original ? { entry: r.original, decision: needsConfirmation(r.original) ? 'pending' : 'certain' }
        : { ...r, decision: d })),
  }))

  // The pharmacist typed date and vaccine from the booklet: the row counts as confirmed with
  // those values. A changed vaccine drops the reader's exact type (vaccine_code): a rule
  // that needs it asks instead of using a stale one.
  const editRow = (i: number, fix: { date: string | null; vaccine: Vaccine | null }) => setS((prev) => ({
    ...prev,
    rows: prev.rows.map((r, j) => {
      if (j !== i) return r
      const original = r.original ?? r.entry
      const sameVaccine = fix.vaccine === (original.vaccine ?? null)
      return {
        original,
        decision: 'confirmed',
        entry: { ...original, date: fix.date, vaccine: fix.vaccine, confirmed: true,
          vaccine_code: sameVaccine ? original.vaccine_code : null, product: sameVaccine ? original.product : null },
      }
    }),
  }))

  // An open fact answered right in a result card: counts as answered (it shows under "Your
  // answers" and can be changed there), and the timer restarts like any change of answer.
  const answerFact = (fact: string, value: 'yes' | 'no') => {
    answer(fact, value)
    patch(restartTimer())
    setScreen('questions')
  }

  const changeAnswer = (fact: string, value: 'yes' | 'no') => {
    if ((s.facts as Record<string, string>)[fact] === value) return
    // Back through the questions: if the change opens a question that was skipped
    // before (a hard stop flipped to "no"), it is asked now; otherwise straight to the result.
    setS((prev) => ({ ...prev, facts: { ...prev.facts, [fact]: value }, ...restartTimer() }))
    setScreen('questions')
  }

  // ---- render -------------------------------------------------------------------
  const patientAnswer = fresh?.answers.find((a) => a.vaccine === s.patient)
  const canEditBooklet = s.rows.length > 0 // every row can be corrected, also the certain ones

  const nextFact = fresh?.next_questions.find((f) => f !== 'age') ?? null
  const askAge = Boolean(fresh && !nextFact && fresh.next_questions.includes('age'))

  // A new step for the animations: every screen, and every new question.
  const step = screen === 'questions' ? (askAge ? 'qage' : `q${s.answered.length}`) : screen
  let body: ReactNode
  if (screen === 'setup') {
    body = <SetupScreen T={T} canton={canton} branch={branch} onBranch={setBranch} onCanton={setCanton}
      onDone={() => setScreen('start')} />
  } else if (screen === 'start') {
    body = <StartScreen T={T} onManual={startManual} onPatientScan={() => { clear(); setPatientMode(true) }} />
  } else if (screen === 'booklet') {
    body = <ScanScreen T={T} uploadEnabled={!USE_MOCK && !s.demo} onScan={scan} onNo={noBooklet} />
  } else if (screen === 'questions' && askAge) {
    body = <AgeQuestion T={T} entry={s.entry} person={s.person} reading={reading}
      onDone={(entry) => patch({ entry })} />
  } else if (screen === 'questions') {
    body = <QuestionScreen T={T} fact={nextFact} number={s.answered.length + 1}
      reading={reading} onAnswer={answer} />
  } else if (screen === 'entry') {
    body = <DetailsScreen T={T} rows={s.rows} entry={s.entry} person={s.person} hasBooklet={s.hasBooklet}
      reading={reading} waitForRead={reading && s.detailsDone} readFailed={readFailed} onEntry={(entry) => patch({ entry })} onDecide={decide} onEdit={editRow}
      onDone={detailsDone} />
  } else if (screen === 'patient' && patientAnswer) {
    body = <PatientScreen T={T} answer={patientAnswer} onBack={() => setScreen('results')} />
  } else if (screen === 'sheet' && fresh && canton) {
    body = <PatientSheet lang={lang} res={fresh} session={s} canton={canton} branch={branch}
      onBack={() => { patch({ autoSheet: false }); setScreen('results') }} />
  } else if (fresh) {
    body = <ResultsScreen T={T} lang={lang} res={fresh} session={s}
      hasPatientText={(a) => Boolean(a.reasons?.[0] && hasTemplate(lang, `pt_${a.reasons[0].template}`))}
      onPatient={(v) => { patch({ patient: v }); setScreen('patient') }}
      onSheet={() => setScreen('sheet')}
      onChangeAnswer={changeAnswer}
      onAnswerFact={answerFact}
      onChangeBooklet={canEditBooklet ? () => { patch(restartTimer()); setScreen('entry') } : null}
      onChangeEntry={s.manual ? () => { patch(restartTimer()); setScreen('entry') } : null} />
  } else {
    body = <p className="muted">{T('ui_loading')}</p>
  }

  // The patient self-scan: its own screens, Hygi and a plain header (no canton, no assistant).
  // It needs the pharmacy's canton, so the setup comes first if none is set.
  if (patientMode && canton) {
    return (
      <div id="app" data-step="patient-scan" className="patient-mode">
        <div className="ribbon page" aria-hidden="true"><span /><span /><span /></div>
        <Header T={T} lang={lang} canton={null} branch="" patientMode
          onLang={setLang} onCanton={() => undefined} onClear={() => setSessionNo((n) => n + 1)} onHome={() => setSessionNo((n) => n + 1)} />
        <main>
          <PatientScan key={sessionNo} T={T} lang={lang} canton={canton} demoBooklet={patientDemo}
            autoStart={sessionNo === 0 && new URLSearchParams(location.search).get('skip') === '1'}
            onPharmacist={() => { setPatientMode(false); clear() }} />
        </main>
      </div>
    )
  }

  return (
    <div id="app" data-step={screen}>
      {/* the colour blobs of the start page, in the margins of every following page (behind the cards) */}
      {screen !== 'start' && screen !== 'setup' && (
        <div className="ribbon page" aria-hidden="true"><span /><span /><span /></div>
      )}
      <Header T={T} lang={lang} canton={canton} branch={branch}
        onLang={setLang} onCanton={() => setScreen('setup')} onClear={clear} onHome={clear} />
      {USE_MOCK && <p className="mock">{T('mock_badge')}</p>}
      {error && <p className="error" role="alert">{T('ui_api_error')} ({error})</p>}
      {canton && (assistantOpen
        ? <AssistantPanel key={sessionNo} T={T} canton={canton} facts={request?.facts ?? null}
            known={{ dates: s.person?.birth_date ? [s.person.birth_date] : [] }} today={TODAY}
            onShowResults={fresh ? () => { setScreen('results'); setAssistantOpen(false) } : null}
            onAnswer={answer} onClose={() => setAssistantOpen(false)} />
        : <button type="button" className="assistant-open" onClick={() => setAssistantOpen(true)}><img src="/favicon.svg" alt="" />{T('assistant_open')}</button>)}
      <StepBar T={T} screen={screen} />
      <main>
        <Transition screen={screen} step={step}>{body}</Transition>
      </main>
      <Companion T={T} screen={screen} step={step} />
    </div>
  )
}
