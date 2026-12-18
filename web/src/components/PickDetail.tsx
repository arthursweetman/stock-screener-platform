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
  const [interval, setInterval] = useState('1wk')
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
          {img && <img src={img} alt={`${ticker} price chart`} onClick={() => setViewerOpen(true)} className="mx-auto max-h-[420px] w-auto cursor-zoom-in rounded-lg" />}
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

type Quarter = {
  fiscalDateEnding: string
  reportedEPS: number | null
  totalRevenue: string | null // the API sends it comma-formatted
  pct_change_eps: number | null
  pct_change_revenue: number | null
}

const usd = (v: number) => {
  const a = Math.abs(v)
  return `${v < 0 ? '-' : ''}$${a >= 1e9 ? `${(a / 1e9).toFixed(1)}B` : a >= 1e6 ? `${(a / 1e6).toFixed(0)}M` : a.toFixed(2)}`
}

function GrowthChart({ ticker }: { ticker: string }) {
  const [rows, setRows] = useState<Quarter[]>([])
  const [raw, setRaw] = useState(false)
  const [hover, setHover] = useState<number | null>(null)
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

  const eps = rows.map((q) => (raw ? q.reportedEPS : q.pct_change_eps) ?? 0)
  const sales = rows.map((q) => (raw ? Number(q.totalRevenue?.replace(/,/g, '')) || 0 : (q.pct_change_revenue ?? 0)))
  const fmt = raw ? usd : pct

  // Each series gets its own y axis; zero sits at the same height on both
  const W = 800, H = 160, top = 30, left = 64, right = 736
  const neg = Math.max(...[eps, sales].map((xs) => -Math.min(0, ...xs) / (Math.max(0, ...xs) - Math.min(0, ...xs) || 1)))
  const zeroY = top + (1 - neg) * H
  const scale = (xs: number[]) => Math.max(Math.max(0, ...xs) / (1 - neg), neg ? -Math.min(0, ...xs) / neg : 0) || 1
  const [se, ss] = [scale(eps), scale(sales)]
  const y = (v: number, s: number) => zeroY - (v / s) * H
  const ticks = [1 - neg, 0, ...(neg ? [-neg] : [])]
  const slot = (right - left) / rows.length
  const bar = (v: number, s: number, x: number, color: string) => (
    <rect x={x} width={slot * 0.3} y={Math.min(y(v, s), zeroY)} height={Math.max(Math.abs(y(v, s) - zeroY), 1)} rx={3} fill={color} />
  )

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h2 className="mr-2 font-display text-lg font-semibold">Growth by quarter</h2>
        <Toggle active={!raw} onClick={() => setRaw(false)}>Year-over-year change</Toggle>
        <Toggle active={raw} onClick={() => setRaw(true)}>Reported EPS and sales</Toggle>
        {hover != null && (
          <span className="ml-auto text-sm tabular-nums text-muted">
            {rows[hover].fiscalDateEnding}: <b className="text-accent">EPS {fmt(eps[hover])}</b> · <b className="text-drop">Sales {fmt(sales[hover])}</b>
          </span>
        )}
      </div>
      <svg viewBox={`0 0 ${W} ${top + H + 40}`} className="w-full" onMouseLeave={() => setHover(null)} role="img" aria-label={`${ticker} EPS and sales by quarter`}>
        <text x={left - 8} y={12} textAnchor="end" fontSize="12" fontWeight="600" fill="#2457c5">EPS</text>
        <text x={right + 8} y={12} fontSize="12" fontWeight="600" fill="#c2410c">Sales</text>
        {ticks.map((f) => (
          <g key={f} fontSize="11" fill="#5b606b">
            <line x1={left} x2={right} y1={zeroY - f * H} y2={zeroY - f * H} stroke={f ? '#efede7' : '#d9d6ce'} />
            <text x={left - 8} y={zeroY - f * H + 4} textAnchor="end">{fmt(f * se)}</text>
            <text x={right + 8} y={zeroY - f * H + 4}>{fmt(f * ss)}</text>
          </g>
        ))}
        {rows.map((q, i) => (
          <g key={q.fiscalDateEnding} onMouseEnter={() => setHover(i)}>
            <rect x={left + slot * i} width={slot} y={top} height={H + 30} fill={hover === i ? '#f6f5f1' : 'transparent'} />
            {bar(eps[i], se, left + slot * (i + 0.18), '#2457c5')}
            {bar(sales[i], ss, left + slot * (i + 0.52), '#e8935f')}
            <text x={left + slot * (i + 0.5)} y={top + H + 22} textAnchor="middle" fontSize="11" fill="#5b606b">{q.fiscalDateEnding.slice(0, 7)}</text>
          </g>
        ))}
      </svg>
    </Card>
  )
}
