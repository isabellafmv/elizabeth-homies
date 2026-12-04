// Fixed templates only: the same rule result always renders the same sentence,
// in every language. No language model writes verdict text.
import de from './de.json'
import fr from './fr.json'

const dict = { de, fr } as const
export type Lang = keyof typeof dict

export function t(lang: Lang, template: string, params: Record<string, unknown> = {}): string {
  const raw = (dict[lang] as Record<string, string>)[template] ?? `[${template}]`
  return raw.replace(/\{(\w+)\}/g, (_, k) => String(params[k] ?? ''))
}
