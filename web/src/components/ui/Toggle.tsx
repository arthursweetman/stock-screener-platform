interface ToggleProps {
  active: boolean
  onClick: () => void
  children: React.ReactNode
}

export function Toggle({ active, onClick, children }: ToggleProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`min-h-9 rounded-full border px-4 text-sm font-medium transition-colors ${
        active ? 'border-ink bg-ink text-white' : 'border-line bg-white text-ink hover:border-muted'
      }`}
    >
      {children}
    </button>
  )
}
