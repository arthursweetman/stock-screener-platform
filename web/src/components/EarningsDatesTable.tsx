interface EarningsDatesTableProps {
  rows: Array<{ ticker: string; earnings_date: string }>
}

export function EarningsDatesTable({ rows }: EarningsDatesTableProps) {
  if (rows.length === 0) return null
  return (
    <div className="mt-4 rounded border bg-white p-3 shadow-sm">
      <div className="mb-2 text-sm font-medium text-gray-700">Earnings Dates</div>
      <div className="max-h-[40vh] overflow-auto">
        <table className="min-w-full divide-y text-sm">
          <thead className="bg-gray-50">
            <tr className="text-left">
              <th className="px-3 py-2 font-medium">Ticker</th>
              <th className="px-3 py-2 font-medium">Earnings Date</th>
            </tr>
          </thead>
          <tbody className="divide-y bg-white">
            {rows.map((row) => (
              <tr key={`${row.ticker}-${row.earnings_date}`}>
                <td className="px-3 py-2">{row.ticker}</td>
                <td className="px-3 py-2">{row.earnings_date}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

