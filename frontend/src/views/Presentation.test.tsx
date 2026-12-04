import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { LazyMotion, domAnimation } from 'framer-motion'
import { expect, it, vi } from 'vitest'
import { WorkspaceProvider } from '../workspace'
import Presentation from './Presentation'

it('navigates by button, keyboard and slide selector, labels the conceptual slide and exits', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 503 })))
  // jsdom exposes the dialog element but does not implement the modal methods.
  const show = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal')
  const hide = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close')
  Object.defineProperties(HTMLDialogElement.prototype, {
    showModal: { configurable: true, value(this: HTMLDialogElement) { this.open = true } },
    close: { configurable: true, value(this: HTMLDialogElement) { this.open = false } },
  })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const host = document.createElement('div')
  const root = createRoot(host)
  const close = vi.fn()
  document.body.append(host)
  const render = async (open: boolean) => act(async () => root.render(<QueryClientProvider client={client}>
    <WorkspaceProvider><LazyMotion features={domAnimation}>
      <button type="button" id="launch">Launch</button>{open && <Presentation close={close} />}
    </LazyMotion></WorkspaceProvider>
  </QueryClientProvider>))
  try {
    await render(false)
    const launch = host.querySelector<HTMLButtonElement>('#launch')!
    launch.focus()
    await render(true)
    const dialog = host.querySelector('dialog')!
    expect(dialog.open).toBe(true)
    expect(dialog.querySelector('h2')?.textContent).toBe('Plan a day of waste collection')
    await act(async () => dialog.querySelector<HTMLButtonElement>('[aria-label="Next slide"]')!.click())
    expect(dialog.querySelector('h2')?.textContent).toBe('The Ibrahimia study')
    await act(async () => dialog.querySelector('h2')!.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true })))
    expect(dialog.textContent).toContain('Conceptual illustration')
    expect(dialog.textContent).not.toContain('Recorded execution evidence')
    await act(async () => {
      const select = dialog.querySelector('select')!
      select.value = '6'
      select.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(dialog.textContent).toContain('No validated run selected')
    await act(async () => dialog.dispatchEvent(new Event('cancel', { cancelable: true })))
    expect(close).toHaveBeenCalledOnce()
    await render(false)
    expect(document.activeElement).toBe(launch)
    expect(host.querySelector('dialog')).toBeNull()
  } finally {
    await act(async () => root.unmount())
    client.clear()
    host.remove()
    if (show) Object.defineProperty(HTMLDialogElement.prototype, 'showModal', show)
    else Reflect.deleteProperty(HTMLDialogElement.prototype, 'showModal')
    if (hide) Object.defineProperty(HTMLDialogElement.prototype, 'close', hide)
    else Reflect.deleteProperty(HTMLDialogElement.prototype, 'close')
    vi.unstubAllGlobals()
  }
})
