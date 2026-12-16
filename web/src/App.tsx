import { useState } from 'react'
import { DataTable } from './components/DataTable'
import { CompanyInfo } from './components/CompanyInfo'
// import { PicksHistory } from './components/PicksHistory'
import { CurrentPicks } from './components/CurrentPicks'
import ImageViewer from './components/ImageViewer.tsx'
import { MarketAverages } from './components/MarketAverages'
import { Card } from './components/ui/Card'
import { Toggle } from './components/ui/Toggle'
import { ErrorMessage } from './components/ui/StatusMessage'
import { apiFetch } from './lib/firebase'

function App() {
  const [imgSrc, setImgSrc] = useState<string | null>(null)
  const [ticker, setTicker] = useState<string>('')
  const [period, setPeriod] = useState<string>('1y')
  const [interval, setInterval] = useState<string>('1d')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tableTrigger, setTableTrigger] = useState(0)
  const [viewerOpen, setViewerOpen] = useState(false)

  // Table fetching is handled by DataTable component now.

  async function fetchChart(forTicker?: string) {
    setLoading(true)
    setError(null)
    setImgSrc(null)
    const t = (forTicker ?? ticker).trim()
    if (t) setTableTrigger((x) => x + 1)
    const params = new URLSearchParams({ period, interval })
    if (t) params.set('ticker', t)
    // fetch, not <img src>, so the request can carry the App Check header
    const res = await apiFetch(`/chart?${params}`).catch(() => null)
    if (res?.ok) setImgSrc(URL.createObjectURL(await res.blob()))
    else setError('Failed to load chart image')
    setLoading(false)
  }

  function handlePick(t: string) {
    const up = t.toUpperCase()
    setTicker(up)
    fetchChart(up)
  }

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900">
      <header className="border-b border-gray-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-4 sm:px-6">
          <span className="text-xl font-semibold tracking-tight">📈 Stonks</span>
          <span className="text-sm text-gray-500">Pick tracking &amp; charts</span>
        </div>
      </header>

      <main className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-6 sm:px-6">
        <MarketAverages onSelect={handlePick} />
{/* <PicksHistory /> */}
        <CurrentPicks onSelect={handlePick} />
        <CompanyInfo
          ticker={ticker.trim().toUpperCase()}
          trigger={tableTrigger}
        />

        <Card title="Chart Preview" className="text-left">
          <div className="flex flex-col items-center gap-4">
            <div className="flex items-center gap-3">
              <label htmlFor="ticker" className="text-sm text-gray-700">
                Ticker
              </label>
              <input
                id="ticker"
                type="text"
                inputMode="text"
                placeholder="AAPL"
                value={ticker}
                onChange={(e) => setTicker(e.target.value.toUpperCase())}
                className="uppercase rounded border px-3 py-2 text-center"
                maxLength={16}
                aria-label="Ticker"
              />
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2">
              <span className="text-sm text-gray-700">Period</span>
              {['5y', '4y', '3y', '2y', '1y', '6mo'].map((p) => (
                <Toggle key={p} active={period === p} onClick={() => setPeriod(p)}>
                  {p}
                </Toggle>
              ))}
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2">
              <span className="text-sm text-gray-700">Interval</span>
              {['1mo', '1wk', '1d'].map((i) => (
                <Toggle key={i} active={interval === i} onClick={() => setInterval(i)}>
                  {i}
                </Toggle>
              ))}
            </div>
            <button
              onClick={() => fetchChart()}
              disabled={loading}
              className="rounded bg-blue-600 px-4 py-2 text-white transition-colors hover:bg-blue-700 disabled:opacity-50"
            >
              {loading ? 'Loading…' : 'Load Chart'}
            </button>
            {error && <ErrorMessage message={error} />}
            {imgSrc && (
              <img
                src={imgSrc}
                alt="Chart"
                onClick={() => setViewerOpen(true)}
                className="mx-auto max-h-[70vh] w-auto cursor-zoom-in rounded border bg-white shadow"
              />
            )}
            {viewerOpen && imgSrc && (
              <ImageViewer open={viewerOpen} src={imgSrc} alt="Chart" onClose={() => setViewerOpen(false)} />
            )}
          </div>
        </Card>

        <DataTable
          title="Quarterly Earnings"
          ticker={ticker.trim().toUpperCase()}
          endpoint="/get_earnings_processed_data"
          trigger={tableTrigger}
        />
        <DataTable
          title="Annual Earnings"
          ticker={ticker.trim().toUpperCase()}
          endpoint="/get_annual_earnings"
          trigger={tableTrigger}
        />
        <DataTable
          title="Institutional Holders"
          ticker={ticker.trim().toUpperCase()}
          endpoint="/get_institutional_ownership"
          trigger={tableTrigger}
        />
      </main>
    </div>
  )
}

export default App
