import { useEffect, useState } from 'react'
import { Picks } from './components/Picks'
import { PicksHistory } from './components/PicksHistory'
import { PickDetail } from './components/PickDetail'
import { ErrorMessage, LoadingSpinner } from './components/ui/StatusMessage'
import { apiFetch } from './lib/firebase'
import { streakStart, type Pick, type Run } from './lib/picks'

const INDEXES = { '^GSPC': 'S&P 500', '^DJI': 'Dow Jones', '^IXIC': 'Nasdaq', '^NYA': 'NYSE Composite' }

function App() {
  const [data, setData] = useState<{ picks: Pick[]; history: Run[] } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [ticker, setTicker] = useState('')
  const [query, setQuery] = useState('')

  useEffect(() => {
    apiFetch('/get_picks')
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`Request failed (${res.status})`))))
      .then(setData)
      .catch((e) => setError(e.message))
  }, [])

  function select(t: string) {
    setTicker(t.trim().toUpperCase())
    window.scrollTo(0, 0)
  }

  const picks = data?.picks ?? []
  const history = data?.history ?? []
  const sets = history.map((r) => new Set(r.tickers))
  const prev = sets.at(-2)
  const today = new Set(picks.map((p) => p.ticker))
  const added = new Set(prev ? picks.map((p) => p.ticker).filter((t) => !prev.has(t)) : [])
  const dropped = prev ? [...prev].filter((t) => !today.has(t)).length : null
  const since = new Map(picks.filter((p) => sets.at(-1)?.has(p.ticker)).map((p) => [p.ticker, history[streakStart(sets, p.ticker)].date]))
  const updated = history.at(-1)?.date

  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-6 px-8 py-3.5">
          <button type="button" onClick={() => setTicker('')} className="flex items-center gap-2.5">
            <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
              <rect width="28" height="28" rx="7" fill="#16181D" />
              <path d="M6 19l5-5 4 3 7-8" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <span className="font-display text-[19px] font-bold">Growth Screener</span>
          </button>
          <nav className="flex gap-5 text-sm font-medium text-muted">
            <a href="#picks" onClick={() => setTicker('')}>Current picks</a>
            <a href="#history" onClick={() => setTicker('')}>History</a>
            <a href="#how" onClick={() => setTicker('')}>How it works</a>
          </nav>
          <form className="ml-auto flex items-center gap-3" onSubmit={(e) => (e.preventDefault(), query && select(query))}>
            <label htmlFor="q" className="sr-only">Look up any ticker</label>
            <input id="q" value={query} onChange={(e) => setQuery(e.target.value.toUpperCase())} placeholder="Look up any ticker" maxLength={16} className="min-h-10 w-52 rounded-lg border border-line bg-ground px-3.5 text-sm uppercase placeholder:normal-case" />
            <a href="https://github.com/arthursweetman/stock-screener-platform" className="text-sm font-medium">Source</a>
          </form>
        </div>
      </header>

      <main className="mx-auto flex max-w-[1240px] flex-col gap-10 px-8 pb-16 pt-12">
        {ticker ? (
          <PickDetail key={ticker} ticker={ticker} pick={picks.find((p) => p.ticker === ticker)} since={since.get(ticker)} onBack={() => setTicker('')} />
        ) : (
          <>
            <section>
              {updated && <p className="mb-2.5 text-[13px] font-semibold uppercase tracking-widest text-accent">Updated {new Date(`${updated}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</p>}
              <h1 className="max-w-[820px] font-display text-[44px] font-bold leading-[1.1] tracking-tight">
                {data ? `${picks.length} stocks show fast, accelerating earnings growth today.` : 'Today’s growth stock picks'}
              </h1>
              <p className="mt-4 max-w-[760px] text-[17px] leading-relaxed text-muted">
                Every market day a screener scores about 6,000 NASDAQ and NYSE stocks on earnings growth, then ranks the ones that pass by price strength. They land here as a starting list for research. Not investment advice.
              </p>
              {data && (
                <div className="mt-8 grid max-w-[900px] grid-cols-2 gap-3 sm:grid-cols-4">
                  <Stat value={String(picks.length)} label="current picks" />
                  <Stat value={prev ? `+${added.size}` : '—'} label="new since last run" color="text-accent" />
                  <Stat value={dropped == null ? '—' : `−${dropped}`} label="dropped off" color="text-drop" />
                  <Stat value={String(new Set(picks.map((p) => p.industry ?? 'Other')).size)} label="industries represented" />
                </div>
              )}
              <p className="mt-5 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
                Market indexes:
                {Object.entries(INDEXES).map(([t, name]) => (
                  <button key={t} type="button" onClick={() => select(t)} className="font-medium text-accent">{name}</button>
                ))}
              </p>
            </section>
            {!data && !error && <LoadingSpinner label="Loading picks…" />}
            {error && <ErrorMessage message={error} />}
            {data && <Picks picks={picks} added={added} since={since} onSelect={select} />}
            <PicksHistory history={history} onSelect={select} />
          </>
        )}
        <p className="text-xs text-muted">Fundamentals from Alpha Vantage, prices from Yahoo Finance. The screener runs on Google Cloud Run and stores picks in Firestore.</p>
      </main>
    </div>
  )
}

const Stat = ({ value, label, color = '' }: { value: string; label: string; color?: string }) => (
  <div className="rounded-xl border border-line bg-white px-4.5 py-4">
    <div className={`font-display text-3xl font-bold ${color}`}>{value}</div>
    <div className="text-[13px] text-muted">{label}</div>
  </div>
)

export default App
