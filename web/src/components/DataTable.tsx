import { useEffect, useState } from 'react'

interface DataTableProps {
  title?: string
  baseUrl: string
  ticker: string
  endpoint?: string
  trigger?: number
}

export function DataTable({ title = 'Data', baseUrl, ticker, endpoint = '/get_earnings', trigger = 0 }: DataTableProps) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [columns, setColumns] = useState<string[] | null>(null)
  const [rows, setRows] = useState<any[][] | null>(null)

  useEffect(() => {
    let cancelled = false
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
        const res = await fetch(url.toString(), { headers: { Accept: 'application/json' }, cache: 'no-store' })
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
        if (!cancelled) {
          setColumns(cols)
          setRows(normalized)
        }
      } catch (e: any) {
        if (!cancelled) setError(e?.message ?? 'Failed to load data')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [baseUrl, ticker, endpoint, trigger])

  return (
    <div className="mt-8 text-left">
      <h2 className="mb-3 text-lg font-semibold">{title}</h2>
      {loading && <div className="text-sm text-gray-600">Loading data…</div>}
      {error && <div className="text-sm text-red-600">{error}</div>}
      {columns && rows && rows.length > 0 && (
        <div className="overflow-auto rounded border bg-white">
          <table className="min-w-full divide-y">
            <thead className="bg-gray-50">
              <tr className="text-left text-sm">
                {columns.map((h, i) => (
                  <th key={i} className="px-3 py-2 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y bg-white">
              {rows.map((row, rIdx) => (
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
      {columns && rows && rows.length === 0 && (
        <div className="text-sm text-gray-600">No data found.</div>
      )}
    </div>
  )
}

