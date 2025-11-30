import { useEffect, useState } from 'react'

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
  const [apiEarningsColumns, setApiEarningsColumns] = useState<string[] | null>(null)
  const [apiEarningsRows, setApiEarningsRows] = useState<any[][] | null>(null)
  const [apiEarningsLoading, setApiEarningsLoading] = useState(false)
  const [apiEarningsError, setApiEarningsError] = useState<string | null>(null)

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

  async function loadEarningsJson(t: string) {
    if (!secrets?.cloud_storage_url) {
      setApiEarningsColumns(null)
      setApiEarningsRows(null)
      setApiEarningsError('cloud_storage_url missing in secrets.cfg')
      return
    }
    setApiEarningsLoading(true)
    setApiEarningsError(null)
    setApiEarningsColumns(null)
    setApiEarningsRows(null)
    try {
      const base = secrets.cloud_storage_url.replace(/\/+$/, '')
      const url = new URL(base + '/get_earnings')
      url.searchParams.set('ticker', t.toUpperCase())
      const res = await fetch(url.toString(), { headers: { Accept: 'application/json' }, cache: 'no-store' })
      if (!res.ok) throw new Error(`get_earnings failed (${res.status})`)
      const json = (await res.json()) as { columns?: string[]; rows?: any }
      if (!json || !Array.isArray(json.columns)) {
        throw new Error('Malformed response: expected { columns: string[], rows }')
      }
      const cols = json.columns
      let normalized: any[][]
      if (Array.isArray(json.rows)) {
        const first = json.rows[0]
        if (json.rows.length === 0) {
          normalized = []
        } else if (Array.isArray(first)) {
          normalized = json.rows as any[][]
        } else if (first && typeof first === 'object') {
          normalized = (json.rows as any[]).map((r) => cols.map((c) => (r as any)[c]))
        } else {
          throw new Error('rows must be array of arrays or array of objects')
        }
      } else if (json.rows && typeof json.rows === 'object') {
        const r = json.rows as any
        normalized = [cols.map((c) => r[c])]
      } else if (json.rows == null) {
        normalized = []
      } else {
        throw new Error('rows must be array or object')
      }
      setApiEarningsColumns(cols)
      setApiEarningsRows(normalized)
    } catch (e: any) {
      setApiEarningsError(e?.message ?? 'Failed to load earnings JSON')
    } finally {
      setApiEarningsLoading(false)
    }
  }

  async function fetchChart() {
    if (!secrets?.chart_service_url) {
      setError('chart_service_url is missing in secrets.cfg')
      return
    }
    setLoading(true)
    setError(null)
    setImgSrc(null)
    // Use <img src> to avoid CORS fetch restrictions; add cache-buster
    const url = new URL(secrets.chart_service_url)
    const t = ticker.trim()
    if (t) url.searchParams.set('ticker', t)
    url.searchParams.set('period', period)
    url.searchParams.set('interval', interval)
    url.searchParams.set('eps', showEPS ? '1' : '0')
    url.searchParams.set('_', Date.now().toString())
    setImgLoading(true)
    setImgSrc(url.toString())
    if (t) {
      loadEarningsJson(t)
    } else {
      setApiEarningsColumns(null)
      setApiEarningsRows(null)
      setApiEarningsError('Enter a ticker to load earnings')
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gray-50 p-6 text-gray-900">
      <div className="w-full max-w-xl text-center">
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
          onClick={fetchChart}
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
              onLoad={() => {
                setImgLoading(false)
                setLoading(false)
              }}
              onError={() => {
                setImgLoading(false)
                setLoading(false)
                setError('Failed to load chart image')
              }}
              className="mx-auto max-h-[70vh] w-auto rounded border bg-white shadow"
            />
          </div>
        )}
        {!secrets && !error && (
          <div className="mt-4 text-sm text-gray-600">Loading configuration…</div>
        )}
        <div className="mt-8 text-left">
          <h2 className="mb-3 text-lg font-semibold">Earnings (API)</h2>
          {apiEarningsLoading && <div className="text-sm text-gray-600">Loading earnings…</div>}
          {apiEarningsError && <div className="text-sm text-red-600">{apiEarningsError}</div>}
          {apiEarningsColumns && apiEarningsRows && apiEarningsRows.length > 0 && (
            <div className="overflow-auto rounded border bg-white">
              <table className="min-w-full divide-y">
                <thead className="bg-gray-50">
                  <tr className="text-left text-sm">
                    {apiEarningsColumns.map((h, i) => (
                      <th key={i} className="px-3 py-2 font-medium">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y bg-white">
                  {apiEarningsRows.map((row, rIdx) => (
                    <tr key={rIdx} className="text-sm">
                      {row.map((cell, cIdx) => (
                        <td key={cIdx} className="px-3 py-2">
                          {String(cell)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {apiEarningsColumns && apiEarningsRows && apiEarningsRows.length === 0 && (
            <div className="text-sm text-gray-600">No earnings data found.</div>
          )}
        </div>
      </div>
    </div>
  )
}

export default App
