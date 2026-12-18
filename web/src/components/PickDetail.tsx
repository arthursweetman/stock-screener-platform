import { useEffect, useState } from 'react'
import { apiFetch } from '../lib/firebase'
import { CHECKS, checksPassed, nearHigh, pct, shortDate, type Pick } from '../lib/picks'
import { CompanyInfo } from './CompanyInfo'
import { DataTable } from './DataTable'
import ImageViewer from './ImageViewer.tsx'
import { Card } from './ui/Card'
import { Toggle } from './ui/Toggle'
import { ErrorMessage, LoadingSpinner } from './ui/StatusMessage'

interface PickDetailProps {
  ticker: string
  pick?: Pick
  since?: string
  onBack: () => void
}

export function PickDetail({ ticker, pick, since, onBack }: PickDetailProps) {
  const [period, setPeriod] = useState('1y')
  const [interval, setInterval] = useState('1d')
  const [img, setImg] = useState<string | null>(null)
  const [error, setError] = useState(false)
  const [viewerOpen, setViewerOpen] = useState(false)

  useEffect(() => {
    let active = true
    // fetch, not <img src>, so the request can carry the App Check header
    apiFetch(`/chart?${new URLSearchParams({ ticker, period, interval })}`)
      .then(async (res) => {
        if (!res.ok) throw new Error()
        const url = URL.createObjectURL(await res.blob())
        if (!active) return
        setImg(url)
        setError(false)
      })
      .catch(() => active && setError(true))
    return () => {
      active = false
    }
  }, [ticker, period, interval])

  return (
    <div className="flex flex-col gap-6">
      <button type="button" onClick={onBack} className="self-start text-sm font-medium text-accent">
        ‹ All current picks
      </button>
      <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
        <div>
          <div className="flex flex-wrap items-baseline gap-3.5">
            <h1 className="font-display text-5xl font-bold tracking-tight">{ticker}</h1>
            {pick?.name && <span className="text-2xl font-medium">{pick.name}</span>}
          </div>
          {pick?.sector && <div className="mt-1.5 text-sm text-muted">{[pick.industry, pick.sector].filter(Boolean).join(' · ')}</div>}
        </div>
        <div className="ml-auto flex flex-wrap gap-2.5 text-sm font-medium">
          {since && <span className="rounded-full bg-blue-50 px-3.5 py-2 text-blue-900">On the list since {shortDate(since)}</span>}
          {pick && nearHigh(pick) && <span className="rounded-full bg-emerald-50 px-3.5 py-2 text-emerald-800">Within 20% of 52-week high</span>}
        </div>
      </div>

      <div className="flex flex-wrap items-stretch gap-6">
        <Card className="min-w-0 flex-[999_1_620px]">
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <h2 className="mr-3 font-display text-lg font-semibold">Price</h2>
            {['6mo', '1y', '2y', '3y', '4y', '5y'].map((p) => (
              <Toggle key={p} active={period === p} onClick={() => setPeriod(p)}>{p}</Toggle>
            ))}
            <span className="ml-auto text-sm text-muted">Interval</span>
            {['1d', '1wk', '1mo'].map((i) => (
              <Toggle key={i} active={interval === i} onClick={() => setInterval(i)}>{i}</Toggle>
            ))}
          </div>
          {!img && !error && <LoadingSpinner label="Loading chart…" />}
          {error && <ErrorMessage message="Failed to load chart image" />}
          {img && <img src={img} alt={`${ticker} price chart`} onClick={() => setViewerOpen(true)} className="w-full cursor-zoom-in rounded-lg" />}
          {viewerOpen && img && <ImageViewer open src={img} alt={`${ticker} price chart`} onClose={() => setViewerOpen(false)} />}
        </Card>
        {pick && <WhyOnList pick={pick} />}
      </div>

      <GrowthChart ticker={ticker} />
      <CompanyInfo ticker={ticker} />
      <DataTable title="Quarterly Earnings" ticker={ticker} endpoint="/get_earnings_processed_data" />
      <DataTable title="Annual Earnings" ticker={ticker} endpoint="/get_annual_earnings" />
      <DataTable title="Institutional Holders" ticker={ticker} endpoint="/get_institutional_ownership" />
    </div>
  )
}

function WhyOnList({ pick }: { pick: Pick }) {
  return (
    <aside className="flex-[1_1_320px] rounded-2xl border border-line bg-white p-6">
      <h2 className="mb-1 font-display text-lg font-semibold">Why it's on the list</h2>
      <p className="mb-4 text-sm text-muted">
        Strength <b className="text-ink">{pick.strength == null ? '—' : Math.round(pick.strength)}</b> of 100 ·{' '}
        <b className="text-ink">{checksPassed(pick)} of 5</b> earnings checks · EPS {pct(pick.eps_growth)} · Sales {pct(pick.sales_growth)}
      </p>
      <ul className="flex flex-col gap-3 text-sm">
        {Object.entries(CHECKS).map(([key, label]) => (
          <li key={key} className={`flex gap-2.5 ${pick.conditions[key] ? '' : 'text-muted'}`}>
            <span className={`font-bold ${pick.conditions[key] ? 'text-accent' : 'text-gray-400'}`}>{pick.conditions[key] ? '✓' : '✕'}</span>
            <span className="sr-only">{pick.conditions[key] ? 'Passed:' : 'Not passed:'}</span>
            {label}
          </li>
        ))}
      </ul>
    </aside>
  )
}

type Quarter = { fiscalDateEnding: string; pct_change_eps: number | null; pct_change_revenue: number | null }

function GrowthChart({ ticker }: { ticker: string }) {
  const [rows, setRows] = useState<Quarter[]>([])
  useEffect(() => {
    let active = true
    apiFetch(`/get_earnings_processed_data?ticker=${encodeURIComponent(ticker)}`)
      .then((res) => (res.ok ? res.json() : { rows: [] }))
      .then((json) => active && setRows((json.rows as Quarter[]).slice(0, 8).reverse()))
      .catch(() => {})
    return () => {
      active = false
    }
  }, [ticker])
  if (rows.length === 0) return null
  const max = Math.max(...rows.flatMap((q) => [q.pct_change_eps ?? 0, q.pct_change_revenue ?? 0]), 0.01)
  const bar = (v: number | null) => `${(Math.max(v ?? 0, 0) / max) * 100}%`

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-baseline gap-3">
        <h2 className="font-display text-lg font-semibold">Growth by quarter</h2>
        <span className="text-sm text-muted">Year-over-year change</span>
        <span className="ml-auto flex gap-3.5 text-sm text-muted">
          <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-[3px] bg-accent" />EPS</span>
          <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-[3px] bg-[#e8935f]" />Sales</span>
        </span>
      </div>
      <div className="grid gap-4 border-b border-line" style={{ gridTemplateColumns: `repeat(${rows.length}, minmax(0, 1fr))` }}>
        {rows.map((q) => (
          <div key={q.fiscalDateEnding} title={`EPS ${pct(q.pct_change_eps)}, sales ${pct(q.pct_change_revenue)}`} className="flex h-44 items-end justify-center gap-1">
            <div className="w-5 rounded-t bg-accent" style={{ height: bar(q.pct_change_eps) }} />
            <div className="w-5 rounded-t bg-[#e8935f]" style={{ height: bar(q.pct_change_revenue) }} />
          </div>
        ))}
      </div>
      <div className="mt-2 grid gap-4 text-center text-xs tabular-nums" style={{ gridTemplateColumns: `repeat(${rows.length}, minmax(0, 1fr))` }}>
        {rows.map((q) => (
          <div key={q.fiscalDateEnding}>
            <div className="font-semibold">{pct(q.pct_change_eps)}</div>
            <div className="text-muted">{q.fiscalDateEnding.slice(0, 7)}</div>
          </div>
        ))}
      </div>
    </Card>
  )
}
