import { useEffect, useMemo, useState } from 'react'
import { api, type HttpMethod } from '../lib/api'

type KeyVal = { key: string; value: string }

export function ApiExplorer() {
  const [method, setMethod] = useState<HttpMethod>('GET')
  const [path, setPath] = useState('/health')
  const [headers, setHeaders] = useState<KeyVal[]>([])
  const [body, setBody] = useState('{\n  \n}')
  const [loading, setLoading] = useState(false)
  const [status, setStatus] = useState<number | null>(null)
  const [response, setResponse] = useState<unknown>(null)
  const [error, setError] = useState<string | null>(null)

  const isBodyAllowed = method !== 'GET' && method !== 'DELETE'
  const headersObj = useMemo(() => {
    const out: Record<string, string> = {}
    for (const h of headers) if (h.key) out[h.key] = h.value
    return out
  }, [headers])

  useEffect(() => {
    if (!isBodyAllowed) setBody('')
  }, [isBodyAllowed])

  async function sendRequest() {
    setLoading(true)
    setStatus(null)
    setResponse(null)
    setError(null)
    try {
      const parsedBody = isBodyAllowed && body ? JSON.parse(body) : undefined
      const res = await api.request(path, { method, headers: headersObj, body: parsedBody })
      setStatus(res.status)
      setResponse(res.data)
    } catch (e: any) {
      setStatus(e?.status ?? null)
      setError(e?.data ? JSON.stringify(e.data, null, 2) : e?.message ?? 'Request failed')
    } finally {
      setLoading(false)
    }
  }

  function updateHeader(idx: number, patch: Partial<KeyVal>) {
    setHeaders((prev) => prev.map((h, i) => (i === idx ? { ...h, ...patch } : h)))
  }

  function addHeader() {
    setHeaders((prev) => [...prev, { key: '', value: '' }])
  }
  function removeHeader(idx: number) {
    setHeaders((prev) => prev.filter((_, i) => i !== idx))
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <div className="space-y-4">
        <div className="rounded-lg border bg-white p-4 shadow-sm">
          <div className="flex gap-2">
            <select
              value={method}
              onChange={(e) => setMethod(e.target.value as HttpMethod)}
              className="rounded border px-2 py-1"
            >
              {(['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] satisfies HttpMethod[]).map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
            <input
              value={path}
              onChange={(e) => setPath(e.target.value)}
              className="flex-1 rounded border px-3 py-1"
              placeholder="/api/v1/resource"
            />
            <button
              onClick={sendRequest}
              disabled={loading}
              className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
            >
              {loading ? 'Sending...' : 'Send'}
            </button>
          </div>
        </div>

        <div className="rounded-lg border bg-white p-4 shadow-sm">
          <div className="mb-2 text-sm font-medium">Headers</div>
          <div className="space-y-2">
            {headers.map((h, idx) => (
              <div className="flex gap-2" key={idx}>
                <input
                  value={h.key}
                  onChange={(e) => updateHeader(idx, { key: e.target.value })}
                  className="w-1/3 rounded border px-2 py-1"
                  placeholder="Header"
                />
                <input
                  value={h.value}
                  onChange={(e) => updateHeader(idx, { value: e.target.value })}
                  className="flex-1 rounded border px-2 py-1"
                  placeholder="Value"
                />
                <button
                  onClick={() => removeHeader(idx)}
                  className="rounded border px-2 py-1 text-sm"
                >
                  Remove
                </button>
              </div>
            ))}
            <button onClick={addHeader} className="rounded border px-2 py-1 text-sm">
              Add header
            </button>
          </div>
        </div>

        {isBodyAllowed && (
          <div className="rounded-lg border bg-white p-4 shadow-sm">
            <div className="mb-2 text-sm font-medium">JSON Body</div>
            <textarea
              value={body}
              onChange={(e) => setBody(e.target.value)}
              rows={10}
              className="w-full rounded border p-2 font-mono text-sm"
            />
          </div>
        )}
      </div>

      <div className="space-y-4">
        <div className="rounded-lg border bg-white p-4 shadow-sm">
          <div className="mb-2 flex items-center justify-between">
            <div className="text-sm font-medium">Response</div>
            <div className="text-xs text-gray-500">Status: {status ?? '-'}</div>
          </div>
          {error ? (
            <pre className="overflow-auto rounded bg-red-50 p-3 text-sm text-red-700">
              {error}
            </pre>
          ) : (
            <pre className="overflow-auto rounded bg-gray-50 p-3 text-sm">
              {response ? JSON.stringify(response, null, 2) : 'No response yet'}
            </pre>
          )}
        </div>

        <div className="rounded-lg border bg-white p-4 shadow-sm">
          <div className="mb-2 text-sm font-medium">Environment</div>
          <div className="text-xs text-gray-600">
            Base URL: {import.meta.env.VITE_API_BASE_URL || '(relative)'}
          </div>
        </div>
      </div>
    </div>
  )
}

