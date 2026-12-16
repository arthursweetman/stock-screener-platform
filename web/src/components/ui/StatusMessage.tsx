export function LoadingSpinner({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-2 py-2 text-sm text-gray-500">
      <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-gray-300 border-t-blue-600" />
      {label}
    </div>
  )
}

export function ErrorMessage({ message }: { message: string }) {
  return (
    <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{message}</div>
  )
}

export function EmptyMessage({ message }: { message: string }) {
  return <div className="py-2 text-sm text-gray-500">{message}</div>
}
