import { useEffect, useState } from 'react'
import { Card } from './ui/Card'
import { LoadingSpinner, ErrorMessage, EmptyMessage } from './ui/StatusMessage'

interface DataTableProps {
  title?: string
  baseUrl: string
  ticker: string
  endpoint?: string
  trigger?: number
  params?: Record<string, string | number | boolean | null | undefined>
}

export function DataTable({ title = 'Data', baseUrl, ticker, endpoint = '/get_earnings', trigger = 0, params }: DataTableProps) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [columns, setColumns] = useState<string[] | null>(null)
  const [rows, setRows] = useState<any[][] | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    let isActive = true
    async function load() {
      if (!baseUrl) {
        setColumns(null)
        setRows(null)
        setError('cloud_storage_url missing in secrets.cfg')
        return
      }
      if (!ticker) {
        setColumns(null)
        setRows(null)
        setError('Enter a ticker to load data')
        return
      }
      setLoading(true)
      setError(null)
      setColumns(null)
      setRows(null)
      try {
        const base = baseUrl.replace(/\/+$/, '')
        const url = new URL(base + endpoint)
        url.searchParams.set('ticker', ticker.toUpperCase())
        if (params) {
          for (const [k, v] of Object.entries(params)) {
            if (v === undefined || v === null) continue
            url.searchParams.set(k, String(v))
          }
        }
        const res = await fetch(url.toString(), {
          headers: { Accept: 'application/json' },
          cache: 'no-store',
          signal: controller.signal,
        })
        if (!res.ok) throw new Error(`Request failed (${res.status})`)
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
        if (isActive && !controller.signal.aborted) {
          setColumns(cols)
          setRows(normalized)
        }
      } catch (e: any) {
        if (controller.signal.aborted) return
        if (isActive) setError(e?.message ?? 'Failed to load data')
      } finally {
        if (isActive && !controller.signal.aborted) setLoading(false)
      }
    }
    load()
    return () => {
      isActive = false
      controller.abort()
    }
  }, [baseUrl, ticker, endpoint, trigger, params ? JSON.stringify(params) : ''])

  return (
    <Card title={title} className="mt-6 text-left">
      {loading && <LoadingSpinner label="Loading data…" />}
      {error && <ErrorMessage message={error} />}
      {columns && rows && rows.length > 0 && (
        <div className="max-h-[60vh] w-full overflow-x-auto overflow-y-auto rounded border">
          <table className="min-w-max w-full divide-y">
            <thead className="sticky top-0 z-10 bg-gray-50">
              <tr className="text-left text-sm">
                {columns.map((h, i) => (
                  <th key={i} className="whitespace-nowrap px-3 py-2 font-medium text-gray-700">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((row, rIdx) => (
                <tr key={rIdx} className={`text-sm ${rIdx % 2 === 1 ? 'bg-gray-50/60' : 'bg-white'}`}>
                  {row.map((cell, cIdx) => (
                    <td key={cIdx} className="whitespace-nowrap px-3 py-2">
                      {String(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {columns && rows && rows.length === 0 && <EmptyMessage message="No data found." />}
    </Card>
  )
}

