import { useEffect, useState } from 'react'

type Secrets = {
  chart_service_url?: string
}

function App() {
  const [secrets, setSecrets] = useState<Secrets | null>(null)
  const [imgSrc, setImgSrc] = useState<string | null>(null)
  const [imgLoading, setImgLoading] = useState(false)
  const [ticker, setTicker] = useState<string>('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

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
    url.searchParams.set('_', Date.now().toString())
    setImgLoading(true)
    setImgSrc(url.toString())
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
      </div>
    </div>
  )
}

export default App
