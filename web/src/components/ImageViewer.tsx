import { useEffect, useRef, useState } from 'react'

interface ImageViewerProps {
  open: boolean
  src: string | null
  alt?: string
  onClose: () => void
}

export default function ImageViewer({ open, src, alt = 'Image', onClose }: ImageViewerProps) {
  const [scale, setScale] = useState(1)
  const [tx, setTx] = useState(0)
  const [ty, setTy] = useState(0)
  const dragging = useRef<null | { x: number; y: number }>(null)
  const imgRef = useRef<HTMLImageElement | null>(null)

  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [open])

  useEffect(() => {
    if (!open) return
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose()
      if (e.key === '+') setScale((s) => Math.min(5, s + 0.2))
      if (e.key === '-') setScale((s) => Math.max(0.2, s - 0.2))
      if (e.key === '0') reset()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  useEffect(() => {
    if (open) {
      // reset on open
      setScale(1)
      setTx(0)
      setTy(0)
    }
  }, [open, src])

  function reset() {
    setScale(1)
    setTx(0)
    setTy(0)
  }

  function onWheel(e: React.WheelEvent) {
    e.preventDefault()
    const imgEl = imgRef.current
    if (!imgEl) return
    const rect = imgEl.getBoundingClientRect()
    const cursorX = e.clientX - rect.left - rect.width / 2
    const cursorY = e.clientY - rect.top - rect.height / 2

    const delta = -e.deltaY
    const step = delta > 0 ? 0.1 : -0.1
    setScale((s) => {
      const next = Number(Math.min(5, Math.max(0.2, s + step)).toFixed(3))
      const ratio = next / s
      // Adjust translate so the point under the cursor stays in place
      setTx((t) => t + (1 - ratio) * (cursorX - t))
      setTy((t) => t + (1 - ratio) * (cursorY - t))
      return next
    })
  }

  function onMouseDown(e: React.MouseEvent) {
    e.preventDefault()
    dragging.current = { x: e.clientX, y: e.clientY }
  }
  function onMouseMove(e: React.MouseEvent) {
    if (!dragging.current) return
    const dx = e.clientX - dragging.current.x
    const dy = e.clientY - dragging.current.y
    dragging.current = { x: e.clientX, y: e.clientY }
    setTx((v) => v + dx)
    setTy((v) => v + dy)
  }
  function onMouseUp() {
    dragging.current = null
  }

  if (!open || !src) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2 overscroll-none"
      onWheel={(e) => e.preventDefault()}
      onTouchMove={(e) => e.preventDefault()}
      role="dialog"
      aria-modal="true"
    >
      <div
        className="relative max-h-full max-w-full select-none"
      >
        <div className="absolute right-2 top-2 z-10 flex gap-2">
          <button
            onClick={() => setScale((s) => Math.max(0.2, s - 0.2))}
            className="rounded bg-white/90 px-2 py-1 text-sm shadow"
            aria-label="Zoom out"
          >
            −
          </button>
          <button
            onClick={() => setScale((s) => Math.min(5, s + 0.2))}
            className="rounded bg-white/90 px-2 py-1 text-sm shadow"
            aria-label="Zoom in"
          >
            +
          </button>
          <button
            onClick={reset}
            className="rounded bg-white/90 px-2 py-1 text-sm shadow"
            aria-label="Reset"
          >
            Reset
          </button>
          <button
            onClick={onClose}
            className="rounded bg-white/90 px-2 py-1 text-sm shadow"
            aria-label="Close"
          >
            Close
          </button>
        </div>
        <div
          className="overflow-hidden rounded bg-white"
          onWheel={onWheel}
          onMouseDown={onMouseDown}
          onMouseMove={onMouseMove}
          onMouseUp={onMouseUp}
          onMouseLeave={onMouseUp}
          style={{ cursor: dragging.current ? 'grabbing' : 'grab' }}
        >
          <img
            ref={imgRef}
            src={src}
            alt={alt}
            className="block max-h-[95vh] max-w-[96vw]"
            style={{
              transform: `translate(${tx}px, ${ty}px) scale(${scale})`,
              transformOrigin: 'center center',
            }}
            draggable={false}
          />
        </div>
      </div>
    </div>
  )
}

