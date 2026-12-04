import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, expect, it, vi } from 'vitest'
import Simulation from './Simulation'
import { WorkspaceProvider } from '../workspace'
import type { Area, RunResponse, Truck } from '../api/schema.generated'

vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)

const source = { kind: 'fixture', source: 'Test-only directed matrix', detail: '', sha256: null } as const
const area: Area = { area_id: 'A1', name: 'Fixture A1', population: 1, area_km2: 1,
  reference_kg_per_day: 12, data_status: 'synthetic', source_reference: source.source }
const truck: Truck = { truck_id: 'T1', capacity_kg: 10, max_range_km: 15, cost_per_km_egp: 2, active: true, status: 'Active' }
const result: RunResponse = { run_id: 'fixture-partial-run', result: {
  state: 'partial', seed: 42, fleet_provenance: source, matrix_provenance: source, runtime_seconds: 0.1,
  demand: { mode: 'fixture', values: [{ area_id: 'A1', waste_kg: 12 }], provenance: source, day_type: null, reference_date: null },
  assignment: { assignments: [], ga_estimates: null, convergence_history: [], ga_objective: null, truck_estimates: [] },
  plan: { assignments: [], trips: [], uncollected: [{ area_id: 'A1', waste_kg: 2 }], reasons: [] },
  validation: { valid: true, feasible: false, issues: [], planning_demand_kg: 12, predicted_demand_kg: null,
    planned_collected_kg: 10, uncollected_kg: 2, coverage_pct: 83.333, distance_km: 8,
    estimated_cost_egp: 16, capacity_utilization_pct: 100, trip_count: 1,
    capacity_violations: 0, range_violations: 0, trucks: [] },
  source_issues: [],
} }

afterEach(() => { vi.restoreAllMocks() })

it('executes the selected test fixture through the API and marks the previous result after a mode change', async () => {
  const replies: Record<string, unknown> = {
    '/api/v1/dataset?mode=reference': { areas: [area] },
    '/api/v1/dataset?mode=fixture': { areas: [area] },
    '/api/v1/fleet?mode=reference': { trucks: [truck] },
    '/api/v1/fleet?mode=fixture': { trucks: [truck] },
    '/api/v1/health': { gis: { ready: false, message: 'GIS missing' }, ann: { ready: true } },
    '/api/v1/scenarios': result,
  }
  const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => Response.json(replies[String(url)]))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const host = document.createElement('div')
  document.body.append(host)
  const root = createRoot(host)
  async function until(predicate: () => boolean) {
    for (let attempt = 0; attempt < 30 && !predicate(); attempt += 1) {
      await act(async () => { await new Promise((resolve) => setTimeout(resolve, 8)) })
    }
    expect(predicate()).toBe(true)
  }
  const mode = () => host.querySelector('select')!
  async function select(value: string) {
    await act(async () => {
      mode().value = value
      mode().dispatchEvent(new Event('change', { bubbles: true }))
    })
  }

  try {
    await act(async () => root.render(<QueryClientProvider client={client}>
      <WorkspaceProvider><Simulation /></WorkspaceProvider>
    </QueryClientProvider>))
    const withText = (text: string) => Array.from(host.querySelectorAll('button')).find((item) => item.textContent?.includes(text))!
    const factor = () => Array.from(host.querySelectorAll('input[type="number"]')).find((input) =>
      input.closest('label')?.textContent === 'Global demand multiplier (exact)') as HTMLInputElement
    await act(async () => withText('Surge ×1.25').click())
    expect(factor().value).toBe('1.25')
    await act(async () => withText('Reset draft').click())
    expect(factor().value).toBe('1')
    await select('fixture')
    await until(() => !host.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled)
    await act(async () => host.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
    await until(() => host.textContent!.includes('Partial plan'))
    const request = fetcher.mock.calls.find(([url]) => url === '/api/v1/scenarios')?.[1]
    expect(JSON.parse(String(request?.body))).toEqual({
      scenario: { mode: 'fixture', demand_multiplier: 1, areas: [], trucks: [] }, seed: 42,
    })
    expect(host.textContent).toContain('incomplete demand coverage')
    await select('ann')
    expect(host.textContent).toContain('Showing the previous run snapshot')
    expect(host.textContent).toContain('GIS missing')
    expect(host.querySelector<HTMLButtonElement>('button[type="submit"]')?.disabled).toBe(true)
  } finally {
    await act(async () => root.unmount())
    client.clear()
    host.remove()
  }
})
