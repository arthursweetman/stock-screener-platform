import { useEffect, useState } from 'react'
import { DataTable } from './components/DataTable'
import { CompanyInfo } from './components/CompanyInfo'
import { PicksHistory } from './components/PicksHistory'
import { CurrentPicks } from './components/CurrentPicks'
import ImageViewer from './components/ImageViewer.tsx'
import { MarketAverages } from './components/MarketAverages'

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
    <div className="flex min-h-screen flex-col items-center justify-center bg-gray-50 p-6 text-gray-900">
      <div className="w-full max-w-xl text-center">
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
        <h1 className="mb-6 text-2xl font-semibold">Chart Preview</h1>
        <div className="mx-auto mb-4 flex max-w-md items-center justify-center gap-3">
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
        <div className="mx-auto mb-3 flex max-w-xl flex-wrap items-center justify-center gap-2">
          <span className="text-sm text-gray-700">Period</span>
          {['5y', '4y', '3y', '2y', '1y', '6mo'].map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setPeriod(p)}
              className={`rounded border px-3 py-1 text-sm ${
                period === p
                  ? 'border-blue-600 bg-blue-600 text-white'
                  : 'bg-white text-gray-700 hover:bg-gray-50'
              }`}
              aria-pressed={period === p}
            >
              {p}
            </button>
          ))}
        </div>
        <div className="mx-auto mb-4 flex max-w-xl flex-wrap items-center justify-center gap-2">
          <span className="text-sm text-gray-700">Interval</span>
          {['1mo', '1wk', '1d'].map((i) => (
            <button
              key={i}
              type="button"
              onClick={() => setInterval(i)}
              className={`rounded border px-3 py-1 text-sm ${
                interval === i
                  ? 'border-blue-600 bg-blue-600 text-white'
                  : 'bg-white text-gray-700 hover:bg-gray-50'
              }`}
              aria-pressed={interval === i}
            >
              {i}
            </button>
          ))}
          <span className="ml-4 text-sm text-gray-700">Show EPS</span>
          <button
            type="button"
            onClick={() => setShowEPS((v) => !v)}
            className={`rounded border px-3 py-1 text-sm ${
              showEPS ? 'border-blue-600 bg-blue-600 text-white' : 'bg-white text-gray-700 hover:bg-gray-50'
            }`}
            aria-pressed={showEPS}
            aria-label="Toggle EPS overlay"
          >
            {showEPS ? 'On' : 'Off'}
          </button>
      </div>
        <button
          onClick={() => fetchChart()}
          disabled={loading || !secrets}
          className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
        >
          {loading || imgLoading ? 'Loading…' : 'Load Chart'}
        </button>
        {error && <div className="mt-4 text-sm text-red-600">{error}</div>}
        {imgSrc && (
          <div className="mt-6">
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
          </div>
        )}
        {viewerOpen && imgSrc && (
          <ImageViewer open={viewerOpen} src={imgSrc} alt="Chart" onClose={() => setViewerOpen(false)} />
        )}
        {!secrets && !error && (
          <div className="mt-4 text-sm text-gray-600">Loading configuration…</div>
        )}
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
      </div>
    </div>
  )
}

export default App
