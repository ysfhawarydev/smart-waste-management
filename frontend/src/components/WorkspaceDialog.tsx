import { useLayoutEffect, useRef } from 'react'
import type { ReactNode } from 'react'

export function WorkspaceDialog({ label, onClose, children, modal = true }: { label: string; onClose: () => void; children: ReactNode; modal?: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useLayoutEffect(() => {
    const element = dialog.current
    if (!element) return
    if (!modal) { element.open = true; return }
    const previous = document.activeElement
    if (element.open) element.close()
    element.showModal()
    element.querySelector<HTMLElement>('[data-dialog-focus]')?.focus()
    return () => {
      element.close()
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus()
    }
  }, [modal])
  return <dialog ref={dialog} open={modal ? undefined : true} className={modal ? "workspace-dialog" : "inline-workspace"}
    role={modal ? undefined : "region"} aria-label={label} onCancel={(event) => {
    event.preventDefault()
    onClose()
  }}>{children}</dialog>
}
