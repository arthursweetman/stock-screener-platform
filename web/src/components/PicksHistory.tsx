import { useState } from 'react'
import { shortDate, streakStart, type Run } from '../lib/picks'

const CELL: Record<string, string> = {
  on: 'bg-accent-soft',
  new: 'bg-accent',
  drop: 'bg-white shadow-[inset_0_0_0_2px_var(--color-drop)]',
  off: 'bg-[#efede7]',
}

// Each ticker's state per run: added, on the list, dropped (the run after it left), or off
function lane(sets: Set<string>[], t: string) {
  return sets.map((s, i) => {
    const before = i > 0 && sets[i - 1].has(t)
    if (s.has(t)) return i > 0 && !before ? 'new' : 'on'
    return before ? 'drop' : 'off'
  })
}

export function PicksHistory({ history, onSelect }: { history: Run[]; onSelect: (t: string) => void }) {
  const [showAll, setShowAll] = useState(false)
  if (history.length < 2) return null
  const sets = history.map((r) => new Set(r.tickers))
  const max = Math.max(...history.map((r) => r.tickers.length))
  const cols = { gridTemplateColumns: `150px repeat(${history.length}, minmax(0, 1fr))` }

  // Current picks, longest-running first, then tickers that dropped off, most recent first
  const lastSeen = (t: string) => sets.length - [...sets].reverse().findIndex((s) => s.has(t))
  const all = [...new Set(history.flatMap((r) => r.tickers))]
  const current = all.filter((t) => sets.at(-1)!.has(t)).sort((a, b) => streakStart(sets, a) - streakStart(sets, b))
  const dropped = all.filter((t) => !sets.at(-1)!.has(t)).sort((a, b) => lastSeen(b) - lastSeen(a))
  const rows = [...current, ...dropped]
  const visible = showAll ? rows : rows.slice(0, 15)

  return (
    <section id="history" className="rounded-2xl border border-line bg-white p-7">
      <div className="mb-5 flex flex-wrap items-end gap-4">
        <div>
          <h2 className="font-display text-2xl font-semibold">Picks over the last {history.length} runs</h2>
          <p className="mt-1.5 text-sm text-muted">How many stocks qualified each run, and how long each has been on the list.</p>
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-4 text-sm text-muted">
          {[['new', 'Added'], ['on', 'On the list'], ['drop', 'Dropped']].map(([k, label]) => (
            <span key={k} className="flex items-center gap-1.5"><span className={`h-3.5 w-3.5 rounded-[3px] ${CELL[k]}`} />{label}</span>
          ))}
        </div>
      </div>
      <div className="overflow-x-auto">
        <div className="min-w-[900px]">
          <div className="grid h-28 items-end gap-[3px]" style={cols}>
            <div className="self-start text-xs text-muted">Picks per run<br /><b className="font-display text-2xl text-ink">{history.at(-1)!.tickers.length}</b></div>
            {history.map((r, i) => {
              const added = i > 0 ? r.tickers.filter((t) => !sets[i - 1].has(t)).length : 0
              return (
                <div key={r.date} title={`${r.date}: ${r.tickers.length} picks, ${added} new`} className="flex h-full flex-col justify-end">
                  <div className="rounded-t-[3px] bg-accent" style={{ height: `${(added / max) * 100}%` }} />
                  <div className="bg-accent-soft" style={{ height: `${((r.tickers.length - added) / max) * 100}%` }} />
                </div>
              )
            })}
          </div>
          <div className="mb-4 mt-1.5 grid gap-[3px] text-[11px] text-muted" style={cols}>
            <span />
            {history.map((r, i) => <span key={r.date} className="whitespace-nowrap">{(history.length - 1 - i) % 5 === 0 ? shortDate(r.date) : ''}</span>)}
          </div>
          <div className="flex flex-col gap-1">
            {visible.map((t) => (
              <div key={t} className="grid items-center gap-[3px]" style={cols}>
                <button type="button" onClick={() => onSelect(t)} className="text-left font-display text-sm font-bold hover:text-accent">{t}</button>
                {lane(sets, t).map((c, i) => <span key={i} className={`h-[18px] rounded-[3px] ${CELL[c]}`} />)}
              </div>
            ))}
          </div>
        </div>
      </div>
      {rows.length > visible.length && (
        <button type="button" onClick={() => setShowAll(true)} className="mt-4 text-sm font-medium text-accent">
          Show all {rows.length} tickers
        </button>
      )}
    </section>
  )
}
