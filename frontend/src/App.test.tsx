import { readFileSync } from 'node:fs'
import { URL as NodeURL } from 'node:url'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { expect, it, vi } from 'vitest'
import App from './App'
import { WorkspaceProvider } from './workspace'
import type { Experiment, RunResponse, Truck } from './api/schema.generated'

const source = { kind: 'fixture', source: 'Synthetic test network', detail: '', sha256: null } as const
const forecast = { kind: 'ann', source: 'Test forecast', detail: '', sha256: null } as const
const areas = ['A1', 'A2'].map((area_id) => ({
  area_id, name: `Area ${area_id}`, population: 500, area_km2: 0.5, reference_kg_per_day: 180,
  data_status: 'Synthetic', source_reference: 'Test workbook',
}))
const fleet: Truck[] = [{ truck_id: 'T1', capacity_kg: 100, max_range_km: 20, cost_per_km_egp: 3, active: true, status: 'Active' }]
const assignments = [{ truck_id: 'T1', area_ids: ['A1'] }]
const run: RunResponse = { run_id: 'connected-run', result: {
  state: 'partial', seed: 42, runtime_seconds: 1, fleet_provenance: source, matrix_provenance: source,
  demand: { mode: 'ann', provenance: forecast, day_type: 'Weekday', reference_date: null,
    values: areas.map((item) => ({ area_id: item.area_id, waste_kg: 100 })) },
  assignment: { assignments, ga_estimates: null, convergence_history: [], ga_objective: null, truck_estimates: [] },
  plan: { assignments, uncollected: [{ area_id: 'A2', waste_kg: 100 }], reasons: [], trips: [{
    truck_id: 'T1', index: 1, departure_depot: 'TRANSFER', return_depot: 'TRANSFER', starting_load_kg: 0, unloaded_kg: 100,
    distance_km: 8, aco: null, stops: [{ area_id: 'A1', pickup_kg: 100, load_after_kg: 100 }], legs: [
      { origin: 'TRANSFER', destination: 'A1', distance_km: 4 }, { origin: 'A1', destination: 'TRANSFER', distance_km: 4 },
    ],
  }] },
  validation: { valid: true, feasible: false, issues: [], planning_demand_kg: 200, predicted_demand_kg: 200,
    planned_collected_kg: 100, uncollected_kg: 100, coverage_pct: 50, distance_km: 8, estimated_cost_egp: 24,
    capacity_utilization_pct: 100, trip_count: 1, capacity_violations: 0, range_violations: 0, trucks: [{
      truck_id: 'T1', planned_collected_kg: 100, distance_km: 8, estimated_cost_egp: 24, capacity_utilization_pct: 100,
      trip_count: 1, capacity_violations: 0, range_violation_km: 0,
    }] },
  source_issues: [],
} }

it('uses one scenario across the workspaces, renders forecast charts, and exports an experiment', async () => {
  const warnings = vi.spyOn(console, 'warn')
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('ResizeObserver', class {
    observe() {}
    disconnect() {}
  })
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(() =>
    ({ measureText: (value: string) => ({ width: value.length * 7 }) }) as CanvasRenderingContext2D)
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(520)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(270)
  const archive: Experiment = JSON.parse(readFileSync(new NodeURL('../../results/phase3/ann_fixture/baselines.json', import.meta.url), 'utf8'))
  const session = { ...archive, experiment_id: 'session-test-study' }
  const ready = { ready: true, code: 'ready', message: 'Available' }
  const missing = { ready: false, code: 'gis_manifest_missing', message: 'GIS bundle missing' }
  const dataset = { areas, historical_records: 14, first_date: '2025-06-01', last_date: '2025-06-07',
    historical_data_statuses: ['Synthetic'], issues: [], provenance: source }
  const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
    const path = String(url)
    if (!path.startsWith('/api/')) return Response.json(archive)
    const response: Record<string, unknown> = {
      '/api/v1/health': { state: 'degraded', gis: missing, geometry: missing, ann: ready, dataset: ready,
        ann_model_loaded: true, ann_run_ready: false, reference_run_ready: false, fixture_run_ready: true },
      '/api/v1/dataset?mode=reference': dataset,
      '/api/v1/fleet?mode=reference': { trucks: fleet, provenance: source },
      '/api/v1/scenarios': run,
      '/api/v1/runs/connected-run/geometry': { state: 'unavailable', points: [], trips: [] },
      '/api/v1/runs/connected-run/explainability': { assignment_diagnostics: [], trips: [], ga_convergence: [] },
      '/api/v1/runs/connected-run/validate': run.result.validation,
      '/api/v1/ann/evaluation': { state: 'unavailable', reason: 'No independent test split' },
      '/api/v1/experiments': session,
      '/api/v1/experiments/session-test-study/report/json': session,
    }
    if (path.startsWith('/api/v1/dataset/history')) return Response.json([])
    if (path === '/api/v1/predictions') return Response.json({
      ...run.result.demand, day_type: JSON.parse(String(init?.body)).day_type,
    })
    if (!(path in response)) return new Response(null, { status: 404 })
    return Response.json(response[path])
  })

  const rootElement = document.documentElement
  const previousTheme = rootElement.dataset.theme
  const storedTheme = localStorage.getItem('wasteflow-theme')
  const previousHash = location.hash
  const host = document.createElement('div')
  document.body.append(host)
  const tree = createRoot(host)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } })
  const download = vi.fn()
  const NativeURL = globalThis.URL
  vi.stubGlobal('URL', class extends NativeURL {
    static createObjectURL = () => 'blob:report-test'
    static revokeObjectURL = () => {}
  })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { download(this.download) })

  const until = async (condition: () => boolean) => {
    for (let i = 0; i < 60 && !condition(); i++) {
      await act(async () => { await new Promise((resolve) => setTimeout(resolve, 12)) })
    }
    expect(condition()).toBe(true)
  }
  const contains = (text: string) => host.textContent?.includes(text) === true
  const button = (text: string) => [...host.querySelectorAll('button')].find((item) => item.textContent?.includes(text))!
  const navigate = async (path: string, title: string) => {
    await act(async () => {
      location.hash = path
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    await until(() => host.querySelector('h1')?.textContent === title)
    expect(host.querySelector('[aria-current="page"]')?.textContent).toBe(title)
  }

  try {
    location.hash = '/overview'
    rootElement.dataset.theme = 'light'
    await act(async () => tree.render(<QueryClientProvider client={client}><WorkspaceProvider><App /></WorkspaceProvider></QueryClientProvider>))
    await until(() => contains('API connected') && contains('GIS pending') && !button('Run weekday scenario')?.disabled)
    expect(contains('Available study inputs')).toBe(true)
    expect(contains('Current collection plan')).toBe(false)
    await act(async () => host.querySelector<HTMLButtonElement>('[role="switch"][aria-label="Dark theme"]')!.click())
    expect(rootElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem('wasteflow-theme')).toBe('dark')

    await navigate('/fleet', 'Fleet Management')
    await until(() => contains('Workbook vehicle'))
    await navigate('/atlas', 'Route Atlas')
    await until(() => contains('Synthetic planning topology') && !!host.querySelector('.diagram'))
    await navigate('/overview', 'Operations Overview')
    await act(async () => button('Run weekday scenario').click())
    await until(() => contains('Current collection plan') && contains('Partial plan'))
    const request = fetcher.mock.calls.find(([url]) => url === '/api/v1/scenarios')?.[1]?.body
    expect(JSON.parse(String(request))).toMatchObject({ scenario: { mode: 'ann_fixture', day_type: 'Weekday' }, seed: 42 })

    await navigate('/fleet', 'Fleet Management')
    await until(() => contains('Scenario vehicle') && contains('1 depot trip'))
    expect([...host.querySelectorAll('a')].some((item) => item.getAttribute('href') === '#/atlas?truck=T1&area=A1')).toBe(true)
    await navigate('/atlas?truck=T1&trip=1', 'Route Atlas')
    expect(contains('T1 · Trip 1')).toBe(true)
    expect(contains('100 kg aboard')).toBe(true)
    const defaultView = host.querySelector('.diagram')!.getAttribute('viewBox')
    await act(async () => host.querySelector<HTMLButtonElement>('[aria-label="Zoom in"]')!.click())
    expect(host.querySelector('.diagram')!.getAttribute('viewBox')).not.toBe(defaultView)

    await navigate('/intelligence', 'Waste Intelligence')
    await until(() => !!host.querySelector('.chart svg'))
    expect(host.querySelector('table[aria-label="ANN forecasts and workbook baseline"]')).not.toBeNull()
    await navigate('/validation', 'System Validation')
    expect(warnings).not.toHaveBeenCalledWith(expect.stringContaining('has been disposed'))
    expect(contains('API connected')).toBe(true)
    expect(contains('Handoff pending')).toBe(true)
    await act(async () => button('Run independent replay').click())
    await until(() => contains('Fresh replay'))
    expect(contains('Feasibility criteria unmet')).toBe(true)

    await navigate('/experiments', 'Experiment Laboratory')
    await until(() => contains('Study comparison') && !!host.querySelector('.chart svg'))
    await act(async () => {
      const details = [...host.querySelectorAll('details')].find((item) => item.querySelector('summary')?.textContent === 'Configure an experiment')!
      details.open = true
      button('Run experiment').click()
    })
    await until(() => contains('session-test-study'))
    await navigate('/reports', 'Reports')
    await until(() => contains('Four-arm comparison'))
    const html = host.querySelector<HTMLAnchorElement>('a[aria-label="Download Printable HTML for Four-arm comparison"]')
    expect(html?.download).toBe('wasteflow-ann_fixture-baselines.html')
    await act(async () => host.querySelector<HTMLButtonElement>('[aria-label="Download JSON for session-test-study"]')!.click())
    await until(() => download.mock.calls.some(([file]) => file === 'wasteflow-session-test-study.json'))
  } finally {
    await act(async () => tree.unmount())
    client.clear()
    host.remove()
    if (previousTheme === undefined) delete rootElement.dataset.theme
    else rootElement.dataset.theme = previousTheme
    if (storedTheme === null) localStorage.removeItem('wasteflow-theme')
    else localStorage.setItem('wasteflow-theme', storedTheme)
    location.hash = previousHash
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  }
})
