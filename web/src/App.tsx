import { useEffect, useState } from 'react'
import { DataTable } from './components/DataTable'
import { CompanyInfo } from './components/CompanyInfo'
import { PicksHistory } from './components/PicksHistory'
import { CurrentPicks } from './components/CurrentPicks'
import ImageViewer from './components/ImageViewer.tsx'
import { MarketAverages } from './components/MarketAverages'
import { Card } from './components/ui/Card'
import { Toggle } from './components/ui/Toggle'
import { LoadingSpinner, ErrorMessage } from './components/ui/StatusMessage'

type Secrets = {
  chart_service_url?: string
  cloud_storage_url?: string
}

function App() {
  const [secrets, setSecrets] = useState<Secrets | null>(null)
  const [imgSrc, setImgSrc] = useState<string | null>(null)
  const [imgLoading, setImgLoading] = useState(false)
  const [ticker, setTicker] = useState<string>('')
  const [period, setPeriod] = useState<string>('1y')
  const [interval, setInterval] = useState<string>('1d')
  const [showEPS, setShowEPS] = useState<boolean>(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tableTrigger, setTableTrigger] = useState(0)
  const [viewerOpen, setViewerOpen] = useState(false)

  useEffect(() => {
    let cancelled = false
    async function loadSecrets() {
      try {
        const res = await fetch('/secrets.cfg', { cache: 'no-store' })
        if (!res.ok) throw new Error(`Failed to load secrets.cfg (${res.status})`)
        const json = (await res.json()) as Secrets
        if (!cancelled) setSecrets(json)
      } catch (e: any) {
        if (!cancelled) setError(e?.message ?? 'Failed to load configuration')
      }
    }
    loadSecrets()
    return () => {
      cancelled = true
    }
  }, [])

  // Table fetching is handled by DataTable component now.

  async function fetchChart(forTicker?: string) {
    if (!secrets?.chart_service_url) {
      setError('chart_service_url is missing in secrets.cfg')
      return
    }
    setLoading(true)
    setError(null)
    setImgSrc(null)
    // Use <img src> to avoid CORS fetch restrictions; add cache-buster
    const url = new URL(secrets.chart_service_url)
    const t = (forTicker ?? ticker).trim()
    if (t) url.searchParams.set('ticker', t)
    url.searchParams.set('period', period)
    url.searchParams.set('interval', interval)
    url.searchParams.set('eps', showEPS ? '1' : '0')
    url.searchParams.set('_', Date.now().toString())
    setImgLoading(true)
    setImgSrc(url.toString())
    if (t) setTableTrigger((x) => x + 1)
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
        <PicksHistory
          baseUrl={secrets?.cloud_storage_url ?? ''}
        />
        <CurrentPicks
          baseUrl={secrets?.cloud_storage_url ?? ''}
          onSelect={handlePick}
        />
        <CompanyInfo
          baseUrl={secrets?.cloud_storage_url ?? ''}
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
              <span className="ml-4 text-sm text-gray-700">Show EPS</span>
              <Toggle active={showEPS} onClick={() => setShowEPS((v) => !v)} ariaLabel="Toggle EPS overlay">
                {showEPS ? 'On' : 'Off'}
              </Toggle>
            </div>
            <button
              onClick={() => fetchChart()}
              disabled={loading || !secrets}
              className="rounded bg-blue-600 px-4 py-2 text-white transition-colors hover:bg-blue-700 disabled:opacity-50"
            >
              {loading || imgLoading ? 'Loading…' : 'Load Chart'}
            </button>
            {error && <ErrorMessage message={error} />}
            {imgSrc && (
              <img
                src={imgSrc}
                alt="Chart"
                onClick={() => setViewerOpen(true)}
                onLoad={() => {
                  setImgLoading(false)
                  setLoading(false)
                }}
                onError={() => {
                  setImgLoading(false)
                  setLoading(false)
                  setError('Failed to load chart image')
                }}
                className="mx-auto max-h-[70vh] w-auto cursor-zoom-in rounded border bg-white shadow"
              />
            )}
            {viewerOpen && imgSrc && (
              <ImageViewer open={viewerOpen} src={imgSrc} alt="Chart" onClose={() => setViewerOpen(false)} />
            )}
            {!secrets && !error && <LoadingSpinner label="Loading configuration…" />}
          </div>
        </Card>

        <DataTable
          title="Quarterly Earnings"
          baseUrl={secrets?.cloud_storage_url ?? ''}
          ticker={ticker.trim().toUpperCase()}
          endpoint="/get_earnings_processed_data"
          trigger={tableTrigger}
        />
        <DataTable
          title="Annual Earnings"
          baseUrl={secrets?.cloud_storage_url ?? ''}
          ticker={ticker.trim().toUpperCase()}
          endpoint="/get_annual_earnings"
          trigger={tableTrigger}
        />
        <DataTable
          title="Institutional Holders"
          baseUrl={secrets?.cloud_storage_url ?? ''}
          ticker={ticker.trim().toUpperCase()}
          endpoint="/get_institutional_ownership"
          trigger={tableTrigger}
        />
      </main>
    </div>
  )
}

export default App
