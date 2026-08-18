import { useState } from 'react'

interface CardProps {
  title?: string
  headerExtra?: React.ReactNode
  children: React.ReactNode
  className?: string
  defaultOpen?: boolean
}

export function Card({ title, headerExtra, children, className = '', defaultOpen = true }: CardProps) {
  const [open, setOpen] = useState(defaultOpen)
  const collapsible = Boolean(title)

  return (
    <div className={`w-full rounded-lg border border-gray-200 bg-white p-4 shadow-sm ${className}`}>
      {(title || headerExtra) && (
        <div className={`flex flex-wrap items-center justify-between gap-2 ${open ? 'mb-3' : ''}`}>
          {title && (
            <button
              type="button"
              onClick={() => setOpen((v) => !v)}
              disabled={!collapsible}
              className="flex items-center gap-2 text-lg font-semibold text-gray-900 disabled:cursor-default"
              aria-expanded={open}
            >
              {collapsible && (
                <svg
                  viewBox="0 0 20 20"
                  fill="currentColor"
                  className={`h-4 w-4 text-gray-400 transition-transform ${open ? 'rotate-90' : ''}`}
                >
                  <path d="M7.5 4.5l5 5.5-5 5.5V4.5z" />
                </svg>
              )}
              {title}
            </button>
          )}
          {headerExtra}
        </div>
      )}
      {open && children}
    </div>
  )
}
