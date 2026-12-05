// Display only: reasons that differ in nothing but the other vaccine ("same day as
// influenza", "same day as covid19", ...) become one line with a list. The engine's
// answer is unchanged; this only decides how many lines show it.
import type { Text } from '../api/contracts'

/** A reason as shown: like the engine's Text, but "other" may be a list (rendered "a, b and c" by t()). */
export interface ShownText { template: string; params: Record<string, unknown> }

export function mergeReasons(reasons: Text[]): ShownText[] {
  const out: ShownText[] = []
  const lists = new Map<string, unknown[]>() // template + other params -> the merged line's list
  for (const r of reasons) {
    const params = r.params ?? {}
    if (!('other' in params)) {
      out.push({ template: r.template, params })
      continue
    }
    const { other, ...rest } = params
    const key = `${r.template}|${JSON.stringify(Object.entries(rest).sort())}`
    const list = lists.get(key)
    if (list) {
      if (!list.includes(other)) list.push(other)
      continue
    }
    const fresh: unknown[] = [other]
    lists.set(key, fresh)
    out.push({ template: r.template, params: { ...rest, other: fresh } })
  }
  return out
}
