interface ToggleProps {
  active: boolean
  onClick: () => void
  children: React.ReactNode
  variant?: 'primary' | 'accent'
  ariaLabel?: string
}

const variantActiveClasses: Record<NonNullable<ToggleProps['variant']>, string> = {
  primary: 'border-blue-600 bg-blue-600 text-white',
  accent: 'border-green-300 bg-green-50 text-green-800',
}

export function Toggle({ active, onClick, children, variant = 'primary', ariaLabel }: ToggleProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      aria-label={ariaLabel}
      className={`rounded-full border px-3 py-1 text-sm font-medium transition-colors ${
        active ? variantActiveClasses[variant] : 'border-gray-300 bg-white text-gray-700 hover:bg-gray-50'
      }`}
    >
      {children}
    </button>
  )
}
