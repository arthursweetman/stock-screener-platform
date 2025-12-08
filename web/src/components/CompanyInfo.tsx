import { useEffect, useState } from 'react'

type CompanyInfoData = {
  ticker?: string
  name?: string
  country?: string
  industry?: string
  sector?: string
  website?: string
  company_description?: string
  market_cap?: number | string
  floating_shares?: number | string
}

interface CompanyInfoProps {
  baseUrl: string
  ticker: string
  trigger?: number
  endpoint?: string
}

export function CompanyInfo({
  baseUrl,
  ticker,
  trigger = 0,
  endpoint = '/get_company_info',
}: CompanyInfoProps) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [info, setInfo] = useState<CompanyInfoData | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    let isActive = true
    async function load() {
      if (!baseUrl) {
        setInfo(null)
        setError('cloud_storage_url missing in secrets.cfg')
        return
      }
      if (!ticker) {
        setInfo(null)
        setError('Enter a ticker to load company info')
        return
      }
      setLoading(true)
      setError(null)
      setInfo(null)
      try {
        const base = baseUrl.replace(/\/+$/, '')
        const url = new URL(base + endpoint)
        url.searchParams.set('ticker', ticker.toUpperCase())
        const res = await fetch(url.toString(), {
          headers: { Accept: 'application/json' },
          cache: 'no-store',
          signal: controller.signal,
        })
        if (!res.ok) throw new Error(`Request failed (${res.status})`)
        const json = (await res.json()) as CompanyInfoData
        if (isActive && !controller.signal.aborted) {
          setInfo(json)
        }
      } catch (e: any) {
        if (controller.signal.aborted) return
        if (isActive) setError(e?.message ?? 'Failed to load company info')
      } finally {
        if (isActive && !controller.signal.aborted) setLoading(false)
      }
    }
    load()
    return () => {
      isActive = false
      controller.abort()
    }
  }, [baseUrl, ticker, trigger, endpoint])

  const fields: Array<{ label: string; key: keyof CompanyInfoData }> = [
    { label: 'Ticker', key: 'ticker' },
    { label: 'Name', key: 'name' },
    { label: 'Country', key: 'country' },
    { label: 'Industry', key: 'industry' },
    { label: 'Sector', key: 'sector' },
    { label: 'Website', key: 'website' },
    { label: 'Market Cap', key: 'market_cap' },
    { label: 'Floating Shares', key: 'floating_shares' },
  ]

  return (
    <div className="mb-6 w-full text-left">
      <h2 className="mb-3 text-lg font-semibold">Company Info</h2>
      {loading && <div className="text-sm text-gray-600">Loading company info…</div>}
      {error && <div className="text-sm text-red-600">{error}</div>}
      {info && (
        <div className="rounded border bg-white p-4 shadow-sm">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {fields.map(({ label, key }) => {
              const value = info[key]
              if (key === 'website' && typeof value === 'string' && value) {
                const href = value.startsWith('http') ? value : `https://${value}`
                return (
                  <div key={key as string}>
                    <div className="text-xs text-gray-500">{label}</div>
                    <a
                      href={href}
                      target="_blank"
                      rel="noreferrer"
                      className="text-sm text-blue-600 hover:underline"
                    >
                      {value}
                    </a>
                  </div>
                )
              }
              return (
                <div key={key as string}>
                  <div className="text-xs text-gray-500">{label}</div>
                  <div className="text-sm text-gray-900 break-words">
                    {value == null || value === '' ? '—' : String(value)}
                  </div>
                </div>
              )
            })}
          </div>
          {info.company_description && (
            <div className="mt-4">
              <div className="text-xs text-gray-500">Description</div>
              <p className="text-sm text-gray-900 whitespace-pre-line">
                {String(info.company_description)}
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

