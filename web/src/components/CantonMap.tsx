// Pharmacy setup: pick the pharmacy's canton on a map of Switzerland (CLAUDE.md rule 7:
// the canton is the pharmacy's, never the patient's). Every canton is a button: click, or
// Tab + Enter/Space. Outlines: src/lib/cantonMap.ts (generated, scripts/gen-canton-map.mjs).
import { useState } from 'react'
import type { KeyboardEvent } from 'react'
import { CANTON_SHAPES, LAKE_PATHS, MAP_H, MAP_W } from '../lib/cantonMap'
import type { T } from '../types'

/** Below this area (px² in the viewBox) a canton gets a larger invisible click target. */
const SMALL = 1000

export function CantonMap({ T, value, onChange }: { T: T; value: string | null; onChange: (code: string) => void }) {
  const [hover, setHover] = useState<string | null>(null)
  const shown = hover ?? value
  const key = (code: string) => (e: KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onChange(code) }
  }
  return (
    <figure className="canton-map">
      <svg viewBox={`0 0 ${MAP_W} ${MAP_H}`} role="group" aria-label={T('setup_canton')}>
        {CANTON_SHAPES.map((c) => {
          const name = T(`canton_name_${c.code}`)
          return (
            <g key={c.code} role="button" tabIndex={0} aria-pressed={c.code === value} aria-label={`${name} (${c.code})`}
              className={`canton${c.code === value ? ' selected' : ''}${c.code === hover ? ' hover' : ''}`}
              onClick={() => onChange(c.code)} onKeyDown={key(c.code)}
              onMouseEnter={() => setHover(c.code)} onMouseLeave={() => setHover(null)}
              onFocus={() => setHover(c.code)} onBlur={() => setHover(null)}>
              <title>{name}</title>
              <path d={c.d} fillRule="evenodd" />
              {c.area < SMALL && <circle className="hit" cx={c.x} cy={c.y} r={14} />}
            </g>
          )
        })}
        <g className="lakes" aria-hidden="true">{LAKE_PATHS.map((d, i) => <path key={i} d={d} />)}</g>
        <g className="labels" aria-hidden="true">
          {CANTON_SHAPES.map((c) => (
            <text key={c.code} x={c.x} y={c.y + 4}
              className={[c.code === value && 'selected', c.area < 2000 && 'small'].filter(Boolean).join(' ') || undefined}>{c.code}</text>
          ))}
        </g>
      </svg>
      <figcaption>
        <span className="canton-name" aria-live="polite">
          {shown ? `${T(`canton_name_${shown}`)} (${shown})` : T('setup_canton_pick')}
        </span>
        <span className="muted canton-source">{T('setup_map_source')}</span>
      </figcaption>
    </figure>
  )
}
