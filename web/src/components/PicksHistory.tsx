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
  const [filterSales, setFilterSales] = useState(false)
  const [filter5, setFilter5] = useState(false)
  const [filter4, setFilter4] = useState(false)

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

  const datesLimited = useMemo(() => dates.slice(0, 14), [dates])

  const heatmapTickers = useMemo(() => {
    const counts = new Map<string, number>()
    const lastIndex = new Map<string, number>()
    datesLimited.forEach((d, idx) => {
      for (const t of data[d]?.tickers ?? []) {
        const up = t.toUpperCase()
        counts.set(up, (counts.get(up) ?? 0) + 1)
        if (!lastIndex.has(up)) lastIndex.set(up, idx) // first seen is most recent
      }
    })
    return Array.from(counts.keys()).sort((a, b) => {
      const ia = lastIndex.get(a) ?? Number.POSITIVE_INFINITY
      const ib = lastIndex.get(b) ?? Number.POSITIVE_INFINITY
      if (ia !== ib) return ia - ib
      return (counts.get(b) ?? 0) - (counts.get(a) ?? 0)
    })
  }, [datesLimited, data])

  const salesSetsByDate = useMemo(() => {
    const map = new Map<string, Set<string>>()
    for (const d of datesLimited) {
      const set = new Set((data[d]?.tickers_w_sales_growth ?? []).map((t) => t.toUpperCase()))
      map.set(d, set)
    }
    return map
  }, [datesLimited, data])

  const fiveSetsByDate = useMemo(() => {
    const map = new Map<string, Set<string>>()
    for (const d of datesLimited) {
      const set = new Set((data[d]?.tickers_w_5_conditions ?? []).map((t) => t.toUpperCase()))
      map.set(d, set)
    }
    return map
  }, [datesLimited, data])

  const fourSetsByDate = useMemo(() => {
    const map = new Map<string, Set<string>>()
    for (const d of datesLimited) {
      const set = new Set((data[d]?.tickers_w_4_conditions ?? []).map((t) => t.toUpperCase()))
      map.set(d, set)
    }
    return map
  }, [datesLimited, data])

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
      {datesLimited.length > 0 && heatmapTickers.length > 0 && (
        <div className="mb-4 max-h-[50vh] overflow-auto rounded border bg-white p-3 shadow-sm">
          <div className="mb-2 text-sm font-medium text-gray-700">Heatmap (last 14 dates)</div>
          <div className="mb-2 flex items-center gap-2 text-sm">
            <span className="text-gray-700">Filter:</span>
            <button
              type="button"
              onClick={() => setFilterSales((v) => !v)}
              className={`rounded border px-2 py-1 ${filterSales ? 'bg-blue-50 border-blue-300' : 'bg-white hover:bg-gray-50'}`}
              aria-pressed={filterSales}
              aria-label="Filter Sales Growth"
            >
              Sales Growth
            </button>
            <button
              type="button"
              onClick={() => setFilter5((v) => !v)}
              className={`rounded border px-2 py-1 ${filter5 ? 'bg-blue-50 border-blue-300' : 'bg-white hover:bg-gray-50'}`}
              aria-pressed={filter5}
              aria-label="Filter 5 conditions"
            >
              5 Conditions
            </button>
            <button
              type="button"
              onClick={() => setFilter4((v) => !v)}
              className={`rounded border px-2 py-1 ${filter4 ? 'bg-blue-50 border-blue-300' : 'bg-white hover:bg-gray-50'}`}
              aria-pressed={filter4}
              aria-label="Filter 4 conditions"
            >
              4 Conditions
            </button>
          </div>
          <table className="min-w-max border-separate border-spacing-1 text-xs">
            <thead>
              <tr>
                <th className="px-2 py-1 text-left text-gray-600">Ticker</th>
                {datesLimited.map((d) => (
                  <th key={d} className="px-1 py-1 text-gray-500">
                    {d}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {heatmapTickers.filter((t) => {
                // Keep row if it has any visible cell after filters
                return datesLimited.some((d) => {
                  const inSet = (data[d]?.tickers ?? []).some((x) => x.toUpperCase() === t)
                  if (!inSet) return false
                  const inFive = fiveSetsByDate.get(d)?.has(t) ?? false
                  const inFour = fourSetsByDate.get(d)?.has(t) ?? false
                  const inSales = salesSetsByDate.get(d)?.has(t) ?? false
                  const passesConditions = !(filter5 || filter4) || (filter5 && inFive) || (filter4 && inFour)
                  const passesSales = !filterSales || inSales
                  return passesConditions && passesSales
                })
              }).map((t) => (
                <tr key={t}>
                  <td className="px-2 py-1 text-left font-medium">{t}</td>
                  {datesLimited.map((d) => {
                    const inSet = (data[d]?.tickers ?? []).some((x) => x.toUpperCase() === t)
                    const inSales = salesSetsByDate.get(d)?.has(t) ?? false
                    const inFive = fiveSetsByDate.get(d)?.has(t) ?? false
                    const inFour = fourSetsByDate.get(d)?.has(t) ?? false
                    const passesConditions = !(filter5 || filter4) || (filter5 && inFive) || (filter4 && inFour)
                    const passesSales = !filterSales || inSales
                    const passesFilter = passesConditions && passesSales
                    return (
                      <td key={`${t}-${d}`} className="px-1 py-1">
                        <div
                          className={`h-3 w-3 rounded ${
                            inSet && passesFilter ? 'bg-green-400' : 'bg-gray-100'
                          }`}
                          title={`${t} ${inSet ? 'in picks' : 'not in picks'} on ${d}`}
                        />
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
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

