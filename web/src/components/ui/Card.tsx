interface CardProps {
  title?: string
  headerExtra?: React.ReactNode
  children: React.ReactNode
  className?: string
}

export function Card({ title, headerExtra, children, className = '' }: CardProps) {
  return (
    <div className={`w-full rounded-lg border border-gray-200 bg-white p-4 shadow-sm ${className}`}>
      {(title || headerExtra) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="text-lg font-semibold text-gray-900">{title}</h2>}
          {headerExtra}
        </div>
      )}
      {children}
    </div>
  )
}
