// Fixed templates only: the same rule result always renders the same sentence,
// in every language. No language model writes verdict text.
// DE and FR are required by the case; EN and IT are the bonus languages.
// `npm run check:i18n` fails if a key is missing in any language.
import de from './de.json'
import en from './en.json'
import fr from './fr.json'
import it from './it.json'

const dict = { de, fr, en, it } as const
export type Lang = keyof typeof dict
export const LANGS = Object.keys(dict) as Lang[]

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

/** 2026-12-15 -> 15.12.2026 (the Swiss format, the same in all four languages). */
export function formatDate(iso: string): string {
  const [y, m, d] = iso.split('-')
  return `${d}.${m}.${y}`
}

export function hasTemplate(lang: Lang, template: string): boolean {
  return template in dict[lang]
}

/** One param value as text: ISO dates as dd.mm.yyyy, vaccine ids ("dtp") as the vaccine's name. */
function show(lang: Lang, v: unknown): string {
  const d = dict[lang] as Record<string, string>
  if (typeof v !== 'string') return String(v)
  if (ISO_DATE.test(v)) return formatDate(v)
  return d[`vaccine_${v}`] ?? v
}

/** Render a template; ISO dates in params are shown as dd.mm.yyyy, vaccine ids as names, and a list
 *  param as "a, b and c" in the language. A missing template shows as [id]. */
export function t(lang: Lang, template: string, params: Record<string, unknown> = {}): string {
  const raw = (dict[lang] as Record<string, string>)[template]
  if (raw === undefined) return `[${template}]`
  return raw.replace(/\{(\w+)\}/g, (_, k: string) => {
    const v = params[k]
    if (v === undefined || v === null) return ''
    if (Array.isArray(v)) return new Intl.ListFormat(lang, { type: 'conjunction' }).format(v.map((x) => show(lang, x)))
    return show(lang, v)
  })
}
