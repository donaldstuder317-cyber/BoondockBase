import { useEffect, useId, useRef } from 'react'
import Button from './ui/Button'

export default function ConfirmDeleteModal({
  open,
  title,
  message,
  confirmLabel = 'Delete',
  busy = false,
  error = '',
  onConfirm,
  onCancel,
}) {
  const dialogRef = useRef(null)
  const cancelRef = useRef(null)
  const titleId = useId()

  // The parent owns `open`; this keeps the browser's dialog in sync with it.
  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) {
      dialog.showModal()
      cancelRef.current?.focus() // focus the safe choice first
    } else if (!open && dialog.open) {
      dialog.close()
    }
  }, [open])

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault() // Escape: let the parent decide, so state never gets out of sync
        if (!busy) onCancel()
      }}
      onClick={(event) => {
        if (event.target === dialogRef.current && !busy) onCancel() // click on the dimmed backdrop
      }}
      className="m-auto w-[min(90vw,24rem)] rounded-3xl border border-field-line bg-field p-0 text-cream backdrop:bg-black/70"
    >
      <div className="space-y-4 p-6">
        <h2 id={titleId} className="font-display text-3xl font-semibold uppercase tracking-wide">
          {title}
        </h2>
        <p className="text-lg">{message}</p>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
        <div className="flex gap-3">
          <Button
            ref={cancelRef}
            type="button"
            variant="secondary"
            onClick={onCancel}
            disabled={busy}
            className="py-3! text-xl!"
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="destructive"
            onClick={onConfirm}
            disabled={busy}
            className="py-3! text-xl!"
          >
            {busy ? 'Deleting…' : confirmLabel}
          </Button>
        </div>
      </div>
    </dialog>
  )
}
