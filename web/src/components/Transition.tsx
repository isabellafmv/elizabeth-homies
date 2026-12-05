// Seamless screen changes: the new screen glides in from the side and comes into
// focus, its parts one after another, while the page tint flows to the next step's colour.
// Smaller steps (the next question) glide in the same way, only shorter.
import { gsap } from 'gsap'
import { useLayoutEffect, useRef, type ReactNode } from 'react'

const reduceMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

export function Transition({ screen, step, children }: { screen: string; step: string; children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const lastScreen = useRef(screen)

  useLayoutEffect(() => {
    const stage = box.current
    if (!stage || reduceMotion()) return
    const big = lastScreen.current !== screen
    lastScreen.current = screen
    // The screen's own blocks, so they can arrive one after another.
    const root = stage.firstElementChild
    const parts = root && root.children.length > 1 ? Array.from(root.children).slice(0, 8) : [stage]
    const ctx = gsap.context(() => {
      gsap.fromTo(parts,
        { opacity: 0, x: big ? 48 : 24, filter: 'blur(6px)' },
        { opacity: 1, x: 0, filter: 'blur(0px)', duration: big ? 0.7 : 0.5, stagger: big ? 0.06 : 0.03, ease: 'expo.out', clearProps: 'transform,filter,opacity' })
    }, stage)
    return () => ctx.revert()
  }, [screen, step])

  return <div className="stage" ref={box}>{children}</div>
}
