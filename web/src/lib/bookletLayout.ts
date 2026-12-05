// Lays the reader's rows out like the paper booklet: one spread per photo (left and right
// page), each page with its printed section and rows numbered from the top. The pharmacist
// holds the physical booklet next to it and compares. Pure, so it runs under `npm test`.
// Positions come from the reader (HistoryEntry.photo/page/row/section); rows without one
// are listed apart, never placed by guessing.

export type Section = 'dtp_polio' | 'mmr' | 'tbe' | 'influenza' | 'other'

export interface Positioned {
  photo?: number | null
  page?: number | null
  row?: number | null
  section?: Section | null
}

/** One printed row: the indexes (into the input list) read on it; empty = gap. */
export interface LaidRow { row: number; items: number[] }
export interface LaidPage { page: number; side: 'left' | 'right'; section: Section | null; rows: LaidRow[] }
export interface LaidSpread { photo: number; pages: [LaidPage, LaidPage] }
export interface BookletLayout { spreads: LaidSpread[]; unplaced: number[] }

const placed = (e: Positioned): boolean =>
  e.photo != null && e.page != null && e.row != null && (e.page === 2 * e.photo + 1 || e.page === 2 * e.photo + 2)

/** True if at least one row has a position: then the booklet view can be shown. */
export const hasPositions = (entries: Positioned[]): boolean => entries.some(placed)

/** The section most rows of a page sit under (the printed heading); ties: first read. */
function pageSection(entries: Positioned[], items: number[]): Section | null {
  const count = new Map<Section, number>()
  for (const i of items) {
    const s = entries[i].section
    if (s) count.set(s, (count.get(s) ?? 0) + 1)
  }
  let best: Section | null = null
  for (const [s, n] of count) if (best === null || n > (count.get(best) ?? 0)) best = s
  return best
}

export function layoutBooklet(entries: Positioned[]): BookletLayout {
  const unplaced: number[] = []
  const byPage = new Map<number, number[]>()
  let lastPhoto = -1
  entries.forEach((e, i) => {
    if (!placed(e)) { unplaced.push(i); return }
    lastPhoto = Math.max(lastPhoto, e.photo as number)
    byPage.set(e.page as number, [...(byPage.get(e.page as number) ?? []), i])
  })
  const page = (n: number, side: 'left' | 'right'): LaidPage => {
    const items = byPage.get(n) ?? []
    const last = items.reduce((m, i) => Math.max(m, entries[i].row as number), 0)
    const rows: LaidRow[] = Array.from({ length: last }, (_, k) => ({
      row: k + 1, items: items.filter((i) => entries[i].row === k + 1),
    }))
    return { page: n, side, section: pageSection(entries, items), rows }
  }
  // Every photo up to the last one with a row: a spread with nothing read still shows, so the
  // count of spreads matches the booklet.
  const spreads: LaidSpread[] = Array.from({ length: lastPhoto + 1 }, (_, p) => ({
    photo: p, pages: [page(2 * p + 1, 'left'), page(2 * p + 2, 'right')],
  }))
  return { spreads, unplaced }
}
