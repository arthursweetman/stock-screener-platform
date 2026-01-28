import { useEffect, useMemo, useState } from 'react'

type PicksSnapshot = {
  tickers?: string[]
  tickers_w_sales_growth?: string[]
  tickers_w_rs_score?: string[]
  tickers_w_5_conditions?: string[]
  tickers_w_4_conditions?: string[]
}

interface PicksHistoryProps {
  baseUrl: string
  onSelect: (ticker: string) => void
  endpoint?: string
}

export function PicksHistory({ baseUrl, onSelect, endpoint = '/get_picks_history' }: PicksHistoryProps) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [data, setData] = useState<Record<string, PicksSnapshot>>({})
  const [selectedDate, setSelectedDate] = useState<string | null>(null)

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
      setData({})
      try {
        const base = baseUrl.replace(/\/+$/, '')
        const url = new URL(base + endpoint)
        const res = await fetch(url.toString(), {
          headers: { Accept: 'application/json' },
          cache: 'no-store',
          signal: controller.signal,
        })
        if (!res.ok) throw new Error(`Request failed (${res.status})`)
        const json = (await res.json()) as Record<string, PicksSnapshot>
        if (isActive && !controller.signal.aborted) {
          setData(json || {})
        }
      } catch (e: any) {
        if (controller.signal.aborted) return
        if (isActive) setError(e?.message ?? 'Failed to load picks history')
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

  const dates = useMemo(() => {
    const keys = Object.keys(data || {})
    const withParsed = keys.map((k) => ({ k, t: Date.parse(k) }))
    withParsed.sort((a, b) => {
      if (Number.isFinite(a.t) && Number.isFinite(b.t)) return b.t - a.t
      return b.k.localeCompare(a.k) * -1
    })
    return withParsed.map((d) => d.k)
  }, [data])

  useEffect(() => {
    if (!selectedDate && dates.length > 0) {
      setSelectedDate(dates[0])
    }
  }, [dates, selectedDate])

  const snapshot = selectedDate ? data[selectedDate] : undefined
  const picks = snapshot?.tickers ?? []
  const five = snapshot?.tickers_w_5_conditions ?? []
  const four = snapshot?.tickers_w_4_conditions ?? []
  const rs = new Set((snapshot?.tickers_w_rs_score ?? []).map((t) => t.toUpperCase()))
  const sales = new Set((snapshot?.tickers_w_sales_growth ?? []).map((t) => t.toUpperCase()))

  const historySets = useMemo(() => {
    return dates.map((d) => new Set((data[d]?.tickers ?? []).map((t) => t.toUpperCase())))
  }, [dates, data])

  const selectedIndex = selectedDate ? dates.indexOf(selectedDate) : -1
  const streakFor = (ticker: string) => {
    if (selectedIndex < 0) return 0
    const t = ticker.toUpperCase()
    let count = 0
    for (let i = selectedIndex; i < historySets.length; i++) {
      if (historySets[i].has(t)) count++
      else break
    }
    return count
  }

  function renderTickerChip(t: string) {
    const up = t.toUpperCase()
    const isRS = rs.has(up)
    const isSales = sales.has(up)
    const streak = streakFor(up)
    return (
      <button
        key={up}
        type="button"
        onClick={() => onSelect(up)}
        className="flex items-center gap-2 rounded border bg-white px-3 py-1 text-sm hover:bg-gray-50"
        aria-label={`Select ${up}`}
      >
        <span>{up}</span>
        {isRS && <span className="rounded bg-green-50 px-1 text-[10px] text-green-700">RS</span>}
        {isSales && (
          <span className="rounded bg-green-50 px-1 text-[10px] text-green-700">Sales</span>
        )}
        {streak > 1 && (
          <span className="rounded bg-gray-100 px-1 text-[10px] text-gray-600">{streak}d</span>
        )}
      </button>
    )
  }

  return (
    <div className="mb-4 w-full text-left">
      <h2 className="mb-2 text-lg font-semibold">Picks History</h2>
      {loading && <div className="text-sm text-gray-600">Loading history…</div>}
      {error && <div className="text-sm text-red-600">{error}</div>}
      {dates.length > 0 && (
        <div className="mb-3 flex flex-wrap gap-2 overflow-x-auto">
          {dates.map((d) => {
            const snap = data[d]
            const count = snap?.tickers?.length ?? 0
            const active = d === selectedDate
            return (
              <button
                key={d}
                type="button"
                onClick={() => setSelectedDate(d)}
                className={`rounded border px-3 py-1 text-sm ${
                  active ? 'border-blue-600 bg-blue-600 text-white' : 'bg-white hover:bg-gray-50'
                }`}
                aria-pressed={active}
              >
                {d} · {count}
              </button>
            )
          })}
        </div>
      )}
      {snapshot && (
        <div className="rounded border bg-white p-4 shadow-sm">
          <div className="mb-3 text-sm text-gray-600">
            Total picks: {picks.length} · 5 conditions: {five.length} · 4 conditions: {four.length}
          </div>
          <div className="space-y-3">
            <div>
              <div className="mb-1 text-sm font-medium text-gray-700">5 Conditions</div>
              <div className="flex flex-wrap gap-2">
                {five.length > 0 ? five.map(renderTickerChip) : <span className="text-sm text-gray-500">None</span>}
              </div>
            </div>
            <div>
              <div className="mb-1 text-sm font-medium text-gray-700">4 Conditions</div>
              <div className="flex flex-wrap gap-2">
                {four.length > 0 ? four.map(renderTickerChip) : <span className="text-sm text-gray-500">None</span>}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

