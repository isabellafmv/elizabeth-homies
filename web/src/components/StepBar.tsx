// The four steps of a consultation as a slim bar; the line fills as you go.
import type { Screen, T } from '../types'

const STEPS = ['booklet', 'questions', 'entry', 'results'] as const

function indexOf(screen: Screen): number {
  if (screen === 'setup' || screen === 'start') return -1
  if (screen === 'patient' || screen === 'sheet') return STEPS.length - 1
  return Math.max(0, STEPS.indexOf(screen as (typeof STEPS)[number]))
}

export function StepBar({ T, screen }: { T: T; screen: Screen }) {
  const at = indexOf(screen)
  const fill = at < 0 ? 0 : (at / (STEPS.length - 1)) * 100
  return (
    <ol className="stepbar" aria-label={T('guide_label')} style={{ ['--fill' as string]: `${fill}%` }}>
      {STEPS.map((s, i) => (
        <li key={s} className={i < at ? 'done' : i === at ? 'now' : ''} aria-current={i === at ? 'step' : undefined}>
          <span className="pip" aria-hidden="true">{i < at ? '✓' : i + 1}</span>
          {T(`guide_step_${s}`)}
        </li>
      ))}
    </ol>
  )
}
