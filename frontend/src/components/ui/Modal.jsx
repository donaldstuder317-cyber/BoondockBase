import { useEffect, useId, useRef } from 'react'

// A native <dialog>: focus is trapped inside, Escape closes it, and the page behind is inert.
// The parent owns `open`; render the form only while open so it starts fresh every time.
export default function Modal({ open, title, onClose, children }) {
  const dialogRef = useRef(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    else if (!open && dialog.open) dialog.close()
  }, [open])

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault() // Escape: let the parent decide, so state never gets out of sync
        onClose()
      }}
      onClick={(event) => {
        if (event.target === dialogRef.current) onClose() // click on the dimmed backdrop
      }}
      className="m-auto max-h-[90vh] w-[min(92vw,26rem)] overflow-y-auto rounded-3xl border border-field-line bg-field p-0 text-cream backdrop:bg-black/70"
    >
      <div className="space-y-4 p-6">
        <h2 id={titleId} className="font-display text-3xl font-semibold uppercase tracking-wide">
          {title}
        </h2>
        {children}
      </div>
    </dialog>
  )
}
