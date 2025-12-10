import { useEffect, useState } from 'react'

interface CurrentPicksProps {
  baseUrl: string
  onSelect: (ticker: string) => void
  endpoint?: string
}

export function CurrentPicks({ baseUrl, onSelect, endpoint = '/get_current_picks' }: CurrentPicksProps) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tickers, setTickers] = useState<string[]>([])

  useEffect(() => {
    const controller = new AbortController()
    let isActive = true
    async function load() {
      if (!baseUrl) {
        setError('cloud_storage_url missing in secrets.cfg')
        return
      }
      setLoading(true)
      setError(null)
      setTickers([])
      try {
        const base = baseUrl.replace(/\/+$/, '')
        const url = new URL(base + endpoint)
        const res = await fetch(url.toString(), {
          headers: { Accept: 'application/json' },
          cache: 'no-store',
          signal: controller.signal,
        })
        if (!res.ok) throw new Error(`Request failed (${res.status})`)
        const json = (await res.json()) as { picks?: unknown }
        const arr = Array.isArray((json as any).picks) ? ((json as any).picks as any[]) : []
        const keys = arr.map((v) => String(v).toUpperCase())
        if (isActive && !controller.signal.aborted) {
          setTickers(keys)
        }
      } catch (e: any) {
        if (controller.signal.aborted) return
        if (isActive) setError(e?.message ?? 'Failed to load current picks')
      } finally {
        if (isActive && !controller.signal.aborted) setLoading(false)
      }
    }
    load()
    return () => {
      isActive = false
      controller.abort()
    }
  }, [baseUrl, endpoint])

  return (
    <div className="mb-4 w-full text-left">
      <h2 className="mb-2 text-lg font-semibold">Current Picks</h2>
      {loading && <div className="text-sm text-gray-600">Loading picks…</div>}
      {error && <div className="text-sm text-red-600">{error}</div>}
      {tickers.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {tickers.map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => onSelect(t)}
              className="rounded border px-3 py-1 text-sm bg-white hover:bg-gray-50"
              aria-label={`Select ${t}`}
            >
              {t}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

