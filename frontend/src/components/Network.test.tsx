import { readFileSync } from 'node:fs'
import { URL as NodeURL } from 'node:url'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { Network } from './Network'

const styles = readFileSync(new NodeURL('../styles.css', import.meta.url), 'utf8')

it('uses an explicit schematic without coordinates and exposes area selection to the keyboard', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  const root = createRoot(host)
  const onArea = vi.fn()
  try {
    await act(async () => root.render(<Network nodes={['A1', 'A2']} ring area="A1" onArea={onArea} />))
    expect(host.textContent).toContain('Schematic')
    expect(host.textContent).toContain('NO GEOGRAPHIC SCALE')
    expect(host.querySelector('.maplibre-host')).toBeNull()
    const first = host.querySelector('[aria-label="Filter routes by area A1"]')!
    expect(first.getAttribute('aria-pressed')).toBe('true')
    await act(async () => first.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })))
    expect(onArea).toHaveBeenCalledWith('')
  } finally {
    await act(async () => root.unmount())
    vi.unstubAllGlobals()
  }
})

it('keeps A2 selectable while retaining a separate Fit schematic action', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  const root = createRoot(host)
  const onArea = vi.fn()
  try {
    await act(async () => root.render(<Network
      nodes={Array.from({ length: 8 }, (_, index) => `A${index + 1}`)} ring onArea={onArea} />))
    const diagram = host.querySelector('.diagram')!
    const plot = diagram.closest('.schematic-plot')!
    const a2 = plot.querySelector('[aria-label="Filter routes by area A2"] .node-disc')!
    const toolbar = host.querySelector('[aria-label="Schematic controls"]')!
    const zoom = toolbar.querySelector<HTMLButtonElement>('[aria-label="Zoom in"]')!
    const fit = toolbar.querySelector<HTMLButtonElement>('[aria-label="Fit schematic"]')!
    expect(plot.parentElement).toBe(toolbar.parentElement)
    expect(plot.contains(fit)).toBe(false)
    const initialView = diagram.getAttribute('viewBox')
    await act(async () => zoom.click())
    const zoomedView = diagram.getAttribute('viewBox')
    expect(zoomedView).not.toBe(initialView)
    await act(async () => a2.dispatchEvent(new MouseEvent('click', { bubbles: true })))
    expect(onArea).toHaveBeenCalledExactlyOnceWith('A2')
    expect(diagram.getAttribute('viewBox')).toBe(zoomedView)
    await act(async () => fit.click())
    expect(diagram.getAttribute('viewBox')).toBe(initialView)
    expect(onArea).toHaveBeenCalledTimes(1)
  } finally {
    await act(async () => root.unmount())
    vi.unstubAllGlobals()
  }
})

it.each([320, 360, 390, 1440])('uses separate CSS grid areas at %ipx', (width) => {
  const style = document.createElement('style')
  style.textContent = styles.replace(/^@import .*;$/m, '')
  document.head.append(style)
  try {
    // jsdom parses the rules. Apply the width clauses explicitly since it has no layout engine.
    const rules = Array.from(style.sheet!.cssRules).flatMap((rule) => {
      if (rule instanceof CSSStyleRule) return [rule]
      if (!(rule instanceof CSSMediaRule)) return []
      const maxWidth = rule.conditionText.match(/\(max-width: (\d+)px\)/)
      return maxWidth && width <= Number(maxWidth[1])
        ? Array.from(rule.cssRules).filter((child): child is CSSStyleRule => child instanceof CSSStyleRule)
        : []
    })
    const property = (selectors: string[], name: string) => rules
      .filter((rule) => selectors.includes(rule.selectorText))
      .map((rule) => rule.style.getPropertyValue(name)).filter(Boolean).at(-1)
    expect(property(['.schematic-layout'], 'display')).toBe('grid')
    expect(property(['.schematic-layout'], 'grid-template-areas')).toBe(width < 400 ? '"tools" "plot"' : '"plot tools"')
    expect(property(['.schematic-plot'], 'grid-area')).toBe('plot')
    expect(property(['.schematic-tools'], 'grid-area')).toBe('tools')
    expect(property(['.map-tools', '.schematic-tools'], 'position')).toBe('static')
    expect(property(['.map-tools button', '.schematic-tools button'], 'width')).toBe(width < 400 ? '44px' : '37px')
    expect(property(['.map-tools button', '.schematic-tools button'], 'height')).toBe(width < 400 ? '44px' : '36px')
  } finally {
    style.remove()
  }
})
