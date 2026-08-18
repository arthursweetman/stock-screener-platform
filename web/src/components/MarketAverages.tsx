import { Card } from './ui/Card'

interface MarketAveragesProps {
  onSelect: (ticker: string) => void
}

export function MarketAverages({ onSelect }: MarketAveragesProps) {
  const indices = ['^GSPC', '^DJI', '^IXIC', '^NYA']
  return (
    <Card className="mb-4 text-left" title="Market Averages">
      <div className="flex flex-wrap gap-2">
        {indices.map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => onSelect(t)}
            className="rounded-full border border-gray-300 px-3 py-1 text-sm text-gray-700 hover:bg-gray-50"
            aria-label={`Select ${t}`}
          >
            {t}
          </button>
        ))}
      </div>
    </Card>
  )
}
