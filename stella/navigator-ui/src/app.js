// Vaccine Navigator – WP4 interface.
// Swap this import for the real engine once it implements CONTRACT.md.
import { evaluate, CASES } from './engine/mock-engine.js';
import { TODAY, CANTONS, DOCS, STATUS_ORDER, VACCINES } from './contract.js';
import { tr, missingKeys, formatDate, LANG_CODES } from './i18n.js';
import { buildIcs, downloadIcs } from './ics.js';

const USING_MOCK = true;
const PHARMACY_KEY = 'navigator.pharmacy'; // pharmacy settings only, never patient data

// ---------------------------------------------------------------------------
// State. Patient data lives only in memory and is gone on "clear session"
// or page reload.
// ---------------------------------------------------------------------------
const saved = JSON.parse(localStorage.getItem(PHARMACY_KEY) || '{}');
let state = freshSession({ lang: LANG_CODES.includes(saved.lang) ? saved.lang : 'de', canton: saved.canton || null });

function freshSession({ lang, canton }) {
  return {
    lang,
    canton,
    screen: canton ? 'start' : 'setup',
    caseId: null,
    answers: {},
    history: [],
    timerStart: null,
    timerStop: null,
    openCalc: new Set(),
    patientVaccine: null,
    // Counter entry form; caseId 'manual' uses it instead of a demo case.
    entry: { age: '', sex: 'x', requested: [], booklet: false, error: false },
  };
}

function savePharmacy() {
  localStorage.setItem(PHARMACY_KEY, JSON.stringify({ lang: state.lang, canton: state.canton }));
}

function set(patch) {
  state = { ...state, ...patch };
  // Once no open question can change the answer, go straight to the result.
  if (state.screen === 'questions' && runEngine().questions.length === 0) {
    state.screen = 'results';
    state.timerStop = state.timerStop || performance.now();
  }
  render();
}

// ---------------------------------------------------------------------------
// Tiny DOM helper: h('div.class', {attrs}, ...children). Text is always
// inserted as text, never as HTML.
// ---------------------------------------------------------------------------
function h(tag, attrs = {}, ...children) {
  const [name, ...classes] = tag.split('.');
  const el = document.createElement(name);
  if (classes.length) el.className = classes.join(' ');
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className += ` ${v}`;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

/** Translated text as a node; missing templates are shown in red. */
function T(keyOrObj, params) {
  const { missing, text } = tr(state.lang, keyOrObj, params);
  return missing ? h('span.missing', {}, text) : text;
}
const txt = (keyOrObj, params) => tr(state.lang, keyOrObj, params).text;

// ---------------------------------------------------------------------------
// Engine call
// ---------------------------------------------------------------------------
function currentCase() {
  return CASES.find((c) => c.id === state.caseId);
}

function hasBooklet() {
  return state.caseId === 'manual' ? state.entry.booklet : Boolean(currentCase().booklet);
}

function runEngine() {
  if (state.caseId === 'manual') {
    const e = state.entry;
    return evaluate({
      today: TODAY,
      canton: state.canton,
      person: { age: Number(e.age), sex: e.sex === 'x' ? null : e.sex },
      requested: e.requested,
      booklet: e.booklet,
      answers: state.answers,
      history: state.history,
    });
  }
  const c = currentCase();
  return evaluate({
    _mockCase: c.id,
    today: TODAY,
    canton: state.canton,
    person: c.person,
    requested: c.requested,
    answers: state.answers,
    history: state.history,
  });
}

// ---------------------------------------------------------------------------
// Screens
// ---------------------------------------------------------------------------
function header() {
  const running = state.timerStart && !state.timerStop;
  return h('header.top', {},
    h('div.brand', {},
      h('h1', {}, T('app_title')),
      h('p.sub', {}, T('app_subtitle'))),
    h('div.controls', {},
      state.canton && h('button.chip', { onclick: () => set({ screen: 'setup' }), title: txt('setup_title') },
        `${txt('canton_label')}: ${state.canton}`),
      h('span.chip.muted', {}, `${txt('today_label')}: ${formatDate(TODAY)}`),
      h('div.lang', { role: 'group' },
        LANG_CODES.map((l) => h('button', {
          class: l === state.lang ? 'active' : '',
          'aria-pressed': l === state.lang,
          onclick: () => { state.lang = l; savePharmacy(); render(); },
        }, l.toUpperCase()))),
      state.timerStart && h('span.timer', { id: 'timer', class: running ? 'running' : '' }, timerText()),
      h('button.danger', { onclick: clearSession }, T('clear_session'))));
}

function timerText() {
  if (!state.timerStart) return '';
  const end = state.timerStop || performance.now();
  return `${txt('timer_label')}: ${((end - state.timerStart) / 1000).toFixed(1)} s`;
}

function timerClass() {
  const end = state.timerStop || performance.now();
  const s = (end - state.timerStart) / 1000;
  return s < 30 ? 'ok' : s < 60 ? 'warn' : 'late';
}

function clearSession() {
  state = freshSession({ lang: state.lang, canton: state.canton });
  render();
}

function setupScreen() {
  return h('section.card', {},
    h('h2', {}, T('setup_title')),
    h('label', { for: 'canton' }, T('setup_canton')),
    h('select', {
      id: 'canton',
      onchange: (e) => { state.canton = e.target.value; savePharmacy(); set({ screen: 'start' }); },
    },
    h('option', { value: '', disabled: true, selected: !state.canton }, '—'),
    CANTONS.map((c) => h('option', { value: c, selected: c === state.canton }, c))),
    h('p.hint', {}, T('setup_hint')));
}

function startScreen() {
  return h('section.card', {},
    h('h2', {}, T('start_title')),
    h('button.primary.big', { onclick: startManual }, T('start_manual')),
    h('h3.spaced', {}, T('start_demo')),
    h('ul.cases', {},
      CASES.map((c) => h('li', {},
        h('button.case', { onclick: () => startCase(c) },
          h('span.case-canton', {}, c.canton),
          h('span', {}, T(c.titleKey)))))));
}

function startCase(c) {
  state.canton = c.canton; // demo data was prepared for this canton
  state.lang = c.lang;
  savePharmacy();
  set({
    caseId: c.id,
    answers: {},
    history: (c.booklet || []).map((e) => ({ ...e })),
    timerStart: performance.now(),
    timerStop: null,
    openCalc: new Set(),
    screen: c.booklet ? 'booklet' : 'questions',
  });
}

function startManual() {
  // The clock starts when the pharmacist starts typing the case.
  set({
    ...freshSession({ lang: state.lang, canton: state.canton }),
    caseId: 'manual',
    screen: 'entry',
    timerStart: performance.now(),
  });
}

function entryScreen() {
  const e = state.entry;
  // Typing updates the state without re-rendering, so the field keeps focus.
  const setAge = (ev) => { e.age = ev.target.value; };
  const toggle = (v) => set({
    entry: { ...e, requested: e.requested.includes(v) ? e.requested.filter((x) => x !== v) : [...e.requested, v] },
  });
  const submit = (booklet) => {
    const age = Number(e.age);
    if (e.age === '' || !Number.isInteger(age) || age < 0 || age > 120) {
      set({ entry: { ...e, error: true } });
      return;
    }
    set({ entry: { ...e, booklet, error: false }, history: [], screen: booklet ? 'booklet' : 'questions' });
  };

  return h('section.card.entry', {},
    h('h2', {}, T('entry_title')),
    h('form', { onsubmit: (ev) => { ev.preventDefault(); submit(false); } },
      h('label', { for: 'age' }, T('entry_age')),
      h('div.inline', {},
        h('input', {
          id: 'age', type: 'number', inputmode: 'numeric', min: 0, max: 120, value: e.age,
          autofocus: true, oninput: setAge, 'aria-invalid': e.error, 'aria-describedby': 'age-error',
        }),
        h('span.muted', {}, T('entry_age_unit'))),
      e.error && h('p.error', { id: 'age-error', role: 'alert' }, T('entry_age_invalid')),

      h('fieldset', {},
        h('legend', {}, T('entry_sex')),
        h('div.segmented', {},
          ['f', 'm', 'x'].map((s) => h('button', {
            type: 'button', class: s === e.sex ? 'active' : '', 'aria-pressed': s === e.sex,
            onclick: () => set({ entry: { ...e, sex: s } }),
          }, T(`sex_${s}`)))),
        h('p.hint', {}, T('entry_sex_hint'))),

      h('fieldset', {},
        h('legend', {}, T('entry_requested')),
        h('div.chips', {},
          VACCINES.map((v) => h('button', {
            type: 'button', class: e.requested.includes(v) ? 'active' : '', 'aria-pressed': e.requested.includes(v),
            onclick: () => toggle(v),
          }, T(`v_${v}`)))),
        h('p.hint', {}, T('entry_requested_hint'))),

      h('fieldset', {},
        h('legend', {}, T('entry_booklet')),
        h('div.answers', {},
          h('button.big', { type: 'button', onclick: () => submit(true) }, T('entry_booklet_yes')),
          h('button.big.primary', { type: 'submit' }, T('entry_booklet_no'))))));
}

function bookletScreen() {
  const open = state.history.filter((e) => e.confirmed === null).length;
  const decide = (id, value) => set({
    history: state.history.map((e) => (e.id === id ? { ...e, confirmed: value } : e)),
  });

  return h('section.card', {},
    h('h2', {}, T('booklet_title')),
    h('div.upload', {},
      h('label.button', {}, T('booklet_upload'), h('input', { type: 'file', accept: 'image/*', capture: 'environment', disabled: true })),
      h('p.hint', {}, T('booklet_upload_hint'))),
    h('p', {}, T('booklet_hint')),
    !state.history.length && h('p.hint', {}, T('booklet_empty')),
    h('table.entries', {},
      h('tbody', {},
        state.history.map((e) => h('tr', { class: e.confidence !== 'certain' ? 'uncertain' : '' },
          h('td', {}, e.datePrecision === 'year' ? e.date.slice(0, 4) : formatDate(e.date)),
          h('td', {}, h('strong', {}, T(`v_${e.vaccine}`)), h('br'), h('span.muted', {}, e.product)),
          h('td.muted', {}, T('booklet_page', e.booklet)),
          h('td', {},
            e.note && h('p.note', {}, T(e.note)),
            e.confidence === 'certain'
              ? null
              : e.confirmed === null
                ? h('div.actions', {},
                    h('button.ok', { onclick: () => decide(e.id, true) }, T('booklet_confirm')),
                    h('button', { onclick: () => decide(e.id, false) }, T('booklet_reject')))
                : h('div.actions', {},
                    h('span', { class: e.confirmed ? 'tag ok' : 'tag no' }, T(e.confirmed ? 'booklet_confirmed' : 'booklet_rejected')),
                    h('button.link', { onclick: () => decide(e.id, null) }, T('booklet_undo')))))))),
    h('div.footer', {},
      open ? h('span.muted', {}, T('booklet_todo', { n: open })) : h('span'),
      h('button.primary', { disabled: open > 0, onclick: () => set({ screen: 'questions' }) }, T('booklet_done'))));
}

function questionsScreen() {
  const q = runEngine().questions[0];
  const n = Object.keys(state.answers).length + 1;
  const answer = (v) => set({ answers: { ...state.answers, [q.id]: v } });

  return h('section.card.question', {},
    h('p.muted', {}, T('question_progress', { n })),
    q.hardStop && h('span.tag.no', {}, T('hard_stop_badge')),
    h('h2', {}, T(q.key)),
    h('div.answers', {},
      h('button.big', { onclick: () => answer(true) }, T('yes')),
      h('button.big', { onclick: () => answer(false) }, T('no'))));
}

function sourceList(sources) {
  return h('ul.sources', {},
    sources.map((s) => h('li', {},
      h('code', {}, DOCS[s.doc] || s.doc),
      s.page ? ` · ${txt('page_short', { page: s.page })}` : '',
      s.ref ? ` · ${s.ref}` : '')));
}

function resultCard(r) {
  const open = state.openCalc.has(r.vaccine);
  const toggle = () => {
    const next = new Set(state.openCalc);
    next.has(r.vaccine) ? next.delete(r.vaccine) : next.add(r.vaccine);
    set({ openCalc: next });
  };

  return h('article', { class: `result ${r.status}` },
    h('div.light', { 'aria-hidden': true }),
    h('div.body', {},
      h('div.row', {},
        h('h3', {}, T(`v_${r.vaccine}`)),
        h('span.status', {}, T(`status_${r.status}`))),
      h('p.why', {}, r.why ? T(r.why) : ''),
      h('div.facts', {},
        r.action !== 'none' && h('span.fact', {}, T(`action_${r.action}`, { date: r.dueDate })),
        h('span.fact', {}, T(`pharmacy_${r.pharmacy}`)),
        h('span.fact', {}, T(`coverage_${r.coverage}`))),
      h('div.actions', {},
        h('button', { onclick: toggle, 'aria-expanded': open }, T(open ? 'hide_calc' : 'show_calc')),
        r.patientWhy && h('button', { onclick: () => set({ screen: 'patient', patientVaccine: r.vaccine }) }, T('patient_why')),
        r.dueDate && r.dueDate > TODAY && reminderButton(r)),
      open && h('div.calc', {},
        h('ol', {}, r.calculation.map((c) => h('li', {}, T(c)))),
        h('h4', {}, T('sources')),
        sourceList(r.sources))));
}

function reminderButton(r) {
  return h('button', {
    onclick: () => downloadIcs(`${r.vaccine}-${r.dueDate}.ics`, buildIcs({
      date: r.dueDate,
      title: txt('reminder_event', { vaccine: txt(`v_${r.vaccine}`) }),
      description: txt(r.why),
    })),
  }, T('reminder_download'));
}

// Changing a fact restarts the clock: the timer then shows how fast the
// updated answer came (the jury's "change one fact" test).
const restartTimer = () => ({ timerStart: performance.now(), timerStop: null });

function changeAnswer(id, value) {
  if (state.answers[id] === value) return;
  // Back through the questions screen: if the change opens a question that was
  // skipped before (e.g. a hard stop flipped to "no"), it is asked now;
  // otherwise set() goes straight back to the result.
  set({ answers: { ...state.answers, [id]: value }, screen: 'questions', ...restartTimer() });
}

function answersPanel() {
  const ids = Object.keys(state.answers);
  const canEditBooklet = state.history.some((e) => e.confidence !== 'certain');
  const isManual = state.caseId === 'manual';
  if (!ids.length && !canEditBooklet && !isManual) return null;

  return h('section.answers-panel', {},
    h('h3', {}, T('answers_title')),
    ids.length > 0 && h('p.hint', {}, T('answers_hint')),
    h('ul', {},
      ids.map((id) => h('li', {},
        h('span', {}, T(id)),
        h('div.segmented', { role: 'group' },
          [true, false].map((v) => h('button', {
            class: state.answers[id] === v ? 'active' : '',
            'aria-pressed': state.answers[id] === v,
            onclick: () => changeAnswer(id, v),
          }, T(v ? 'yes' : 'no'))))))),
    h('div.actions', {},
      canEditBooklet && h('button', { onclick: () => set({ screen: 'booklet', ...restartTimer() }) }, T('change_booklet')),
      isManual && h('button', { onclick: () => set({ screen: 'entry', ...restartTimer() }) }, T('change_entry'))));
}

function resultsScreen() {
  const res = runEngine();
  const results = [...res.results].sort((a, b) => STATUS_ORDER[a.status] - STATUS_ORDER[b.status]);
  const active = results.filter((r) => r.status !== 'grey');
  const idle = results.filter((r) => r.status === 'grey');

  return h('section', {},
    h('h2', {}, T('results_title')),
    !hasBooklet() && (state.caseId !== 'manual' || state.entry.requested.length > 0) &&
      h('p.hint', {}, T('results_no_booklet')),
    res.referral && h('div.referral', {},
      h('strong', {}, T('referral_title')), ' – ', T(res.referral.why),
      sourceList(res.referral.sources)),
    active.map(resultCard),
    idle.length > 0 && h('details.idle', {},
      h('summary', {}, `${txt('nothing_to_do')} (${idle.length})`),
      idle.map(resultCard)),
    answersPanel());
}

function patientScreen() {
  const r = runEngine().results.find((x) => x.vaccine === state.patientVaccine);
  return h('section.card.patient', {},
    h('button.link', { onclick: () => set({ screen: 'results' }) }, `← ${txt('patient_back')}`),
    h('h2', {}, T('patient_title')),
    h('h3', {}, T(`v_${r.vaccine}`)),
    h('p.big', {}, T(r.patientWhy)),
    h('h4', {}, T('patient_side_effects')),
    h('p.missing', {}, T('pt_side_effects_todo')),
    r.dueDate && r.dueDate > TODAY && h('div.reminder', {},
      h('h4', {}, T('reminder')),
      h('p', {}, T('action_give_from', { date: r.dueDate })),
      reminderButton(r),
      h('p.muted', {}, T('reminder_qr_todo'))),
    h('p.disclaimer', {}, T('patient_disclaimer')),
    h('details', {}, h('summary', {}, T('sources')), sourceList(r.sources)));
}

// ---------------------------------------------------------------------------
// Render loop
// ---------------------------------------------------------------------------
const SCREENS = {
  setup: setupScreen,
  start: startScreen,
  entry: entryScreen,
  booklet: bookletScreen,
  questions: questionsScreen,
  results: resultsScreen,
  patient: patientScreen,
};

function render() {
  document.documentElement.lang = state.lang;
  const root = document.getElementById('app');
  root.replaceChildren(
    header(),
    USING_MOCK && h('p.mock', {}, T('mock_badge')),
    h('main', {}, SCREENS[state.screen]()),
  );
}

setInterval(() => {
  const el = document.getElementById('timer');
  if (!el || !state.timerStart) return;
  el.textContent = timerText();
  el.dataset.level = timerClass();
}, 100);

const missing = missingKeys();
if (missing.length) console.warn('Templates missing in DE or FR:', missing);

// Rehearsal shortcuts: ?case=rochat starts a demo case directly; add &skip=1 to
// confirm every booklet entry and answer every question "no" (for screenshots
// and tests), and &lang=de|fr to force the language.
// ?case=manual opens the entry screen; with &age=62&canton=BE&want=herpes_zoster,rsv
// (+ &skip=1) it fills the form and runs it.
const params = new URLSearchParams(location.search);
const deepLink = CASES.find((c) => c.id === params.get('case'));
if (params.get('case') === 'manual') {
  if (CANTONS.includes(params.get('canton'))) state.canton = params.get('canton');
  if (LANG_CODES.includes(params.get('lang'))) state.lang = params.get('lang');
  startManual();
  if (params.has('age')) {
    state.entry = {
      ...state.entry,
      age: params.get('age'),
      sex: ['f', 'm'].includes(params.get('sex')) ? params.get('sex') : 'x',
      requested: (params.get('want') || '').split(',').filter((v) => VACCINES.includes(v)),
    };
  }
  if (params.get('skip') === '1') {
    set({ screen: 'questions' });
    while (state.screen === 'questions') set({ answers: { ...state.answers, [runEngine().questions[0].id]: false } });
  }
} else if (deepLink) {
  startCase(deepLink);
  if (LANG_CODES.includes(params.get('lang'))) state.lang = params.get('lang');
  if (params.get('skip') === '1') {
    set({ history: state.history.map((e) => ({ ...e, confirmed: e.confirmed ?? true })), screen: 'questions' });
    while (state.screen === 'questions') set({ answers: { ...state.answers, [runEngine().questions[0].id]: false } });
  }
}
render();
