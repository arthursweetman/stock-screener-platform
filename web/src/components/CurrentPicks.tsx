import { useEffect, useState } from 'react'
import { EarningsDatesTable } from './EarningsDatesTable'
import { Card } from './ui/Card'
import { Toggle } from './ui/Toggle'
import { LoadingSpinner, ErrorMessage } from './ui/StatusMessage'

interface CurrentPicksProps {
  baseUrl: string
  onSelect: (ticker: string) => void
  endpoint?: string
}

export function CurrentPicks({ baseUrl, onSelect, endpoint = '/get_current_picks_with_data' }: CurrentPicksProps) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [five, setFive] = useState<string[]>([])
  const [four, setFour] = useState<string[]>([])
  const [rsSet, setRsSet] = useState<Set<string>>(new Set())
  const [salesSet, setSalesSet] = useState<Set<string>>(new Set())
  const [highSet, setHighSet] = useState<Set<string>>(new Set())
  const [highlightRS, setHighlightRS] = useState(true)
  const [highlightSales, setHighlightSales] = useState(true)
  const [highlightHigh, setHighlightHigh] = useState(true)
  const [earningsDates, setEarningsDates] = useState<Array<{ ticker: string; earnings_date: string }>>([])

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
      setFive([])
      setFour([])
      setRsSet(new Set())
      setSalesSet(new Set())
      setHighSet(new Set())
      setEarningsDates([])
      try {
        const base = baseUrl.replace(/\/+$/, '')
        const url = new URL(base + endpoint)
        const res = await fetch(url.toString(), {
          headers: { Accept: 'application/json' },
          cache: 'no-store',
          signal: controller.signal,
        })
        if (!res.ok) throw new Error(`Request failed (${res.status})`)
        const json = (await res.json()) as {
          tickers_w_5_conditions?: unknown
          tickers_w_4_conditions?: unknown
          tickers_w_rs_score?: unknown
          tickers_w_sales_growth?: unknown
          tickers_in_20_perc_of_52_w_high?: unknown
          earnings_dates?: unknown
        }
        const toUpperArray = (v: unknown) =>
          Array.isArray(v) ? v.map((x) => String(x).toUpperCase()) : []
        const fiveArr = toUpperArray(json.tickers_w_5_conditions)
        const fourArr = toUpperArray(json.tickers_w_4_conditions)
        const rsArr = toUpperArray(json.tickers_w_rs_score)
        const salesArr = toUpperArray(json.tickers_w_sales_growth)
        const highArr = toUpperArray(json.tickers_in_20_perc_of_52_w_high)
        const earningsRaw = (json as any).earnings_dates
        let earningsRows: Array<{ ticker: string; earnings_date: string }> = []
        if (earningsRaw && typeof earningsRaw === 'object') {
          earningsRows = Object.entries(earningsRaw as Record<string, unknown>).map(([ticker, date]) => ({
            ticker: String(ticker).toUpperCase(),
            earnings_date: String(date ?? ''),
          }))
        }
        if (isActive && !controller.signal.aborted) {
          setFive(fiveArr)
          setFour(fourArr)
          setRsSet(new Set(rsArr))
          setSalesSet(new Set(salesArr))
          setHighSet(new Set(highArr))
          setEarningsDates(earningsRows)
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
    <Card
      className="mb-4 text-left"
      title="Current Picks"
      headerExtra={
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-gray-700">Highlight:</span>
          <Toggle active={highlightRS} onClick={() => setHighlightRS((v) => !v)} variant="accent" ariaLabel="Toggle RS Score highlighting">
            RS Score
          </Toggle>
          <Toggle active={highlightSales} onClick={() => setHighlightSales((v) => !v)} variant="accent" ariaLabel="Toggle Sales Growth highlighting">
            Sales Growth
          </Toggle>
          <Toggle active={highlightHigh} onClick={() => setHighlightHigh((v) => !v)} variant="accent" ariaLabel="Toggle 20% of 52W High highlighting">
            20% of 52W High
          </Toggle>
        </div>
      }
    >
      {loading && <LoadingSpinner label="Loading picks…" />}
      {error && <ErrorMessage message={error} />}
      {(five.length > 0 || four.length > 0) && (
        <div className="space-y-3">
           {/*
            Intersection logic:
            - If both toggles ON: highlight only tickers present in BOTH sets
            - If one toggle ON: highlight those in that set
            - If none ON: highlight none
          */}
          {(() => {
            const isHighlighted = (t: string) => {
              const inRS = rsSet.has(t)
              const inSales = salesSet.has(t)
              const inHigh = highSet.has(t)
              const enabled = [
                { on: highlightRS, val: inRS },
                { on: highlightSales, val: inSales },
                { on: highlightHigh, val: inHigh },
              ].filter((x) => x.on)
              if (enabled.length === 0) return false
              // intersection across enabled sets
              return enabled.every((x) => x.val)
            }
            return (
              <>
          {five.length > 0 && (
            <div>
              <div className="mb-1 text-sm font-medium text-gray-700">5 Conditions</div>
              <div className="flex flex-wrap gap-2">
                {five.map((t) => {
                  const highlight = isHighlighted(t)
                  return (
                    <button
                      key={t}
                      type="button"
                      onClick={() => onSelect(t)}
                      className={`rounded border px-3 py-1 text-sm ${
                        highlight ? 'bg-green-50 border-green-300' : 'bg-white hover:bg-gray-50'
                      }`}
                      aria-label={`Select ${t}`}
                    >
                      {t}
                    </button>
                  )
                })}
              </div>
            </div>
          )}
          {four.length > 0 && (
            <div>
              <div className="mb-1 text-sm font-medium text-gray-700">4 Conditions</div>
              <div className="flex flex-wrap gap-2">
                {four.map((t) => {
                  const highlight = isHighlighted(t)
                  return (
                    <button
                      key={t}
                      type="button"
                      onClick={() => onSelect(t)}
                      className={`rounded border px-3 py-1 text-sm ${
                        highlight ? 'bg-green-50 border-green-300' : 'bg-white hover:bg-gray-50'
                      }`}
                      aria-label={`Select ${t}`}
                    >
                      {t}
                    </button>
                  )
                })}
              </div>
            </div>
          )}
                </>
              )
            })()}
        </div>
      )}
      <EarningsDatesTable rows={earningsDates} />
    </Card>
  )
}

