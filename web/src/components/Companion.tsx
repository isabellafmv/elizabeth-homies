// "Hygi", the companion: a cute green snake (a nod to the pharmacy snake) that
// guides the pharmacist through the consultation from the bottom right.
// Flat colours, big eyes. It hops on every step, looks towards its hint,
// and is pleased at the result.
// Pure UI: it never shows a verdict, and nothing about it is stored.
import { gsap } from 'gsap'
import { useEffect, useRef, useState } from 'react'
import type { Screen, T } from '../types'

const reduceMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
const STEPS = ['booklet', 'questions', 'entry', 'results'] as const

export function Companion({ T, screen, step }: { T: T; screen: Screen; step: string }) {
  const [small, setSmall] = useState(false)
  const body = useRef<SVGGElement>(null)
  const head = useRef<SVGGElement>(null)
  const bubble = useRef<HTMLDivElement>(null)
  const happy = screen === 'results' || screen === 'patient' || screen === 'sheet'
  const stepName = (STEPS as readonly string[]).includes(screen) ? T(`guide_step_${screen}`) : null

  // Squash, hop and land on every step; the head tilts towards the hint; the hint pops in.
  useEffect(() => {
    if (reduceMotion() || small) return
    const ctx = gsap.context(() => {
      gsap.timeline()
        .to(body.current, { scaleY: 0.86, scaleX: 1.08, duration: 0.12, ease: 'power2.in', transformOrigin: '50% 100%' })
        .to(body.current, { y: -26, scaleY: 1.08, scaleX: 0.95, duration: 0.22, ease: 'power2.out' })
        .to(body.current, { y: 0, scaleY: 1, scaleX: 1, duration: 0.5, ease: 'bounce.out' })
      gsap.fromTo(head.current, { rotation: 0 }, { rotation: -10, duration: 0.5, delay: 0.5, yoyo: true, repeat: 1, ease: 'sine.inOut', transformOrigin: '50% 90%' })
      gsap.fromTo(bubble.current, { scale: 0.6, opacity: 0, y: 10 }, { scale: 1, opacity: 1, y: 0, duration: 0.5, delay: 0.25, ease: 'back.out(2)', transformOrigin: '90% 100%' })
    })
    return () => ctx.revert()
  }, [step, small])

  const wiggle = () => {
    if (reduceMotion()) return
    gsap.fromTo(body.current, { rotation: -7 }, { rotation: 0, duration: 0.9, ease: 'elastic.out(1.1, 0.3)', transformOrigin: '50% 100%' })
  }

  if (small) {
    return (
      <button type="button" className="companion-peek" onClick={() => setSmall(false)} aria-label={T('guide_show')}>
        <svg viewBox="-40 -34 80 50" aria-hidden="true"><Head happy={false} /></svg>
      </button>
    )
  }

  return (
    <aside className="companion" aria-label={T('guide_label')}>
      <div className="companion-bubble" ref={bubble} role="status">
        {stepName && <span className="companion-step">{stepName}</span>}
        <p>{T(`guide_${screen}`)}</p>
        <button type="button" className="link" onClick={() => setSmall(true)}>{T('guide_hide')}</button>
      </div>
      <button type="button" className="companion-figure" onClick={wiggle} aria-label={T('guide_label')}>
        <svg viewBox="-70 -150 140 160" aria-hidden="true">
          <ellipse cx="0" cy="4" rx="48" ry="6" className="shadow" />
          <g ref={body}>
            <g className="idle">
              {/* One snake from tail to head. What lies behind is a shade darker:
                  the tail and the back of the coil; the front of the coil and the neck are light. */}
              <path d="M22 -31 C 36 -31, 50 -33, 61 -39 A 4.5 4.5 0 0 1 64 -30 C 54 -19, 40 -14, 22 -14 Z" className="tail behind" style={{ fill: 'url(#hygi-tail)' }} />
              <defs>
                {/* darkest at the back, light again where the coil comes round to the front */}
                <linearGradient id="hygi-coil" gradientUnits="userSpaceOnUse" x1="-36" y1="0" x2="26" y2="0">
                  <stop offset="0" stopColor="#34b36c" />
                  <stop offset=".55" stopColor="#279255" />
                  <stop offset="1" stopColor="#279255" />
                </linearGradient>
                {/* the tail: from the shade behind the neck to a little lighter at the tip */}
                <linearGradient id="hygi-tail" gradientUnits="userSpaceOnUse" x1="22" y1="0" x2="64" y2="0">
                  <stop offset="0" stopColor="#279255" />
                  <stop offset="1" stopColor="#2fa863" />
                </linearGradient>
              </defs>
              <path d="M26 -26 C 12 -32, -34 -36, -34 -20 L -34 -14" className="snake behind" style={{ stroke: 'url(#hygi-coil)' }} />
              <path d="M-34 -20 L -34 -14 C -34 5, 34 5, 34 -14 C 34 -44, -4 -64, -4 -84" className="snake front" />
              <path d="M-26 -88 C -21 -85, -17.5 -84, -17.5 -80 L 9.5 -80 C 9.5 -84, 13 -85, 18 -88 Z" className="neck" />
              <g ref={head}>
                <g transform="translate(-4 -108)"><Head happy={happy} /></g>
              </g>
            </g>
          </g>
        </svg>
      </button>
    </aside>
  )
}

/** Big round head, big eyes with a highlight, round glasses, blush, a small smile. */
function Head({ happy }: { happy: boolean }) {
  return (
    <g className="head">
      <ellipse cx="0" cy="0" rx="34" ry="28" className="skull" />
      {happy ? (
        <g className="eyes">
          <path d="M-23 0 Q -13 -12 -3 0" className="happy-eye" />
          <path d="M3 0 Q 13 -12 23 0" className="happy-eye" />
        </g>
      ) : (
        <g className="eyes">
          <ellipse cx="-13" cy="-2" rx="12.5" ry="14.5" className="eye" />
          <ellipse cx="13" cy="-2" rx="12.5" ry="14.5" className="eye" />
          <circle cx="-11" cy="1" r="8.5" className="pupil" />
          <circle cx="15" cy="1" r="8.5" className="pupil" />
          <circle cx="-8" cy="-3" r="3.2" className="glint" />
          <circle cx="18" cy="-3" r="3.2" className="glint" />
          <circle cx="-13" cy="5" r="1.4" className="glint" />
          <circle cx="13" cy="5" r="1.4" className="glint" />
          <rect x="-27" y="-17" width="54" height="30" className="lid" />
        </g>
      )}
      {/* round glasses */}
      <g className="glasses">
        <ellipse cx="-14.5" cy="-2" rx="14.5" ry="16" className="lens" />
        <ellipse cx="14.5" cy="-2" rx="14.5" ry="16" className="lens" />
        <path d="M-29 -5 L-34 -8 M29 -5 L34 -8" />
      </g>
      <ellipse cx="-25" cy="14" rx="6" ry="3.6" className="cheek" />
      <ellipse cx="25" cy="14" rx="6" ry="3.6" className="cheek" />
      <path d={happy ? 'M-6 15 Q 0 23 6 15' : 'M-4 17 Q 0 21 4 17'} className="smile" />
    </g>
  )
}
