interface MarketAveragesProps {
  onSelect: (ticker: string) => void
}

export function MarketAverages({ onSelect }: MarketAveragesProps) {
  const indices = ['^GSPC', '^DJI', '^IXIC', '^NYA']
  return (
    <div className="mb-4 w-full text-left">
      <h2 className="mb-2 text-lg font-semibold">Market Averages</h2>
      <div className="flex flex-wrap gap-2">
        {indices.map((t) => (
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
    </div>
  )
}

