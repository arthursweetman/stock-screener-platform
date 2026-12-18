import { useState } from 'react'
import { Toggle } from './ui/Toggle'
import { CHECKS, checksPassed, nearHigh, pct, shortDate, type Pick } from '../lib/picks'

interface PicksProps {
  picks: Pick[]
  added: Set<string>
  since: Map<string, string>
  onSelect: (ticker: string) => void
}

const FILTERS: Record<string, [string, (p: Pick, added: Set<string>) => boolean]> = {
  all: ['All', () => true],
  new: ['New today', (p, added) => added.has(p.ticker)],
  five: ['5 of 5 checks', (p) => checksPassed(p) === 5],
  strong: ['Strength 80+', (p) => (p.strength ?? 0) >= 80],
  sales: ['Sales up 15%+', (p) => (p.sales_growth ?? 0) >= 0.15],
  high: ['Near 52-week high', nearHigh],
}

export function Picks({ picks, added, since, onSelect }: PicksProps) {
  const [filter, setFilter] = useState('all')
  const [view, setView] = useState<'industry' | 'sector' | 'strength'>('industry')
  const [showAll, setShowAll] = useState(false)

  const shown = picks.filter((p) => FILTERS[filter][1](p, added)).sort((a, b) => (b.strength ?? 0) - (a.strength ?? 0))
  const groups = new Map<string, Pick[]>()
  for (const p of shown) {
    const key = view === 'strength' ? 'All picks, strongest first' : (p[view] ?? 'Other')
    groups.set(key, [...(groups.get(key) ?? []), p])
  }
  const sections = [...groups].sort((a, b) => b[1].length - a[1].length)
  const visible = showAll ? sections : sections.slice(0, 6)

  return (
    <section id="picks" className="flex flex-wrap items-start gap-8">
      <div className="min-w-0 flex-[999_1_640px]">
        <div className="mb-6 flex flex-wrap items-center gap-2">
          {Object.entries(FILTERS).map(([id, [label]]) => (
            <Toggle key={id} active={filter === id} onClick={() => setFilter(id)}>
              {id === 'all' ? `All ${picks.length}` : label}
            </Toggle>
          ))}
          <span className="ml-auto text-sm text-muted">View</span>
          {(['industry', 'sector', 'strength'] as const).map((v) => (
            <Toggle key={v} active={view === v} onClick={() => setView(v)}>By {v}</Toggle>
          ))}
        </div>
        {sections.length === 0 && <p className="text-sm text-muted">No picks match this filter.</p>}
        {visible.map(([name, group]) => (
          <div key={name} className="mb-7">
            <h2 className="mb-3 font-display text-xl font-semibold">
              {name} <span className="ml-1 font-sans text-sm font-normal text-muted">{group.length} {group.length === 1 ? 'pick' : 'picks'}</span>
            </h2>
            <div className="grid grid-cols-[repeat(auto-fill,minmax(240px,1fr))] gap-3">
              {group.map((p) => (
                <PickCard key={p.ticker} p={p} isNew={added.has(p.ticker)} since={since.get(p.ticker)} onSelect={onSelect} />
              ))}
            </div>
          </div>
        ))}
        {sections.length > visible.length && (
          <button type="button" onClick={() => setShowAll(true)} className="min-h-10 w-full rounded-full border border-dashed border-line bg-white text-sm font-medium">
            Show {sections.length - visible.length} more groups ({sections.slice(6).reduce((n, [, g]) => n + g.length, 0)} picks)
          </button>
        )}
      </div>
      <HowItWorks />
    </section>
  )
}

function PickCard({ p, isNew, since, onSelect }: { p: Pick; isNew: boolean; since?: string; onSelect: (t: string) => void }) {
  const checks = checksPassed(p)
  return (
    <button
      type="button"
      onClick={() => onSelect(p.ticker)}
      className="flex flex-col gap-2.5 rounded-xl border border-line bg-white p-4 text-left transition hover:border-accent hover:shadow-md"
    >
      <div className="flex w-full items-center gap-2">
        <span className="font-display text-lg font-bold">{p.ticker}</span>
        {isNew && <span className="rounded-full bg-accent px-2 py-0.5 text-[11px] font-semibold text-white">New</span>}
        {!isNew && since && <span className="ml-auto text-xs text-muted">since {shortDate(since)}</span>}
      </div>
      <div className="-mt-1.5 w-full truncate text-sm text-muted">{p.name ?? '—'}</div>
      <div className="flex gap-4 text-sm tabular-nums">
        <Stat label="EPS" value={pct(p.eps_growth)} />
        <Stat label="Sales" value={pct(p.sales_growth)} />
        <Stat label="Strength" value={p.strength == null ? '—' : String(Math.round(p.strength))} />
      </div>
      <div className="flex w-full items-center gap-1">
        <Dots n={checks} />
        <span className="ml-1.5 text-xs text-muted">{checks} of 5 checks</span>
        {nearHigh(p) && <span className="ml-auto rounded-md bg-emerald-50 px-1.5 py-0.5 text-[11px] text-emerald-800">Near high</span>}
      </div>
    </button>
  )
}

const Stat = ({ label, value }: { label: string; value: string }) => (
  <div>
    <div className="text-[11px] text-muted">{label}</div>
    <div className="font-semibold">{value}</div>
  </div>
)

export const Dots = ({ n }: { n: number }) => (
  <span className="inline-flex gap-1" aria-hidden="true">
    {[1, 2, 3, 4, 5].map((i) => (
      <span key={i} className={`h-2.5 w-2.5 rounded-full ${i <= n ? 'bg-accent' : 'bg-line'}`} />
    ))}
  </span>
)

function HowItWorks() {
  return (
    <aside id="how" className="flex-[1_1_280px] rounded-2xl border border-line bg-white p-6 text-sm leading-relaxed">
      <h2 className="mb-1.5 font-display text-lg font-semibold">How a stock makes the list</h2>
      <p className="mb-4 text-muted">It needs two strong quarters plus at least 4 of these 5 earnings checks:</p>
      <ol className="mb-5 flex list-decimal flex-col gap-2 pl-5">
        {Object.values(CHECKS).map((c) => <li key={c}>{c}</li>)}
      </ol>
      <div className="flex flex-col gap-2 border-t border-line pt-4 text-muted">
        <p><b className="text-ink">Strength</b> (0–100) scores price performance against the market from 2 weeks to 1 year. 80+ is strong.</p>
        <p><b className="text-ink">Near high</b> means the price is within 20% of its 52-week high.</p>
        <p>The list is recalculated every market day; a stock stays only while it still qualifies.</p>
      </div>
    </aside>
  )
}
