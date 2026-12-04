import { queryOptions } from '@tanstack/react-query'
import type {
  ACOTrace, GATruckEstimate, PlanIssue, Provenance, Routes, Trip,
} from './schema.generated'

export type Route = keyof Routes
type ParametersFor<R extends Route> = Routes[R]['body'] extends never
  ? { body?: never }
  : { body: Routes[R]['body'] }

interface AnnExplanation {
  area_id: string
  day_type: 'Weekday' | 'Weekend'
  feature: 'population' | 'area_km2'
  supported_inputs: string[]
  architecture: { type: string; units?: number; activation?: string; batch_shape?: (number | null)[] }[]
  baseline_feature_value: number
  baseline_kg: number
  observations: { multiplier: number; feature_value: number; prediction_kg: number; difference_kg: number }[]
  model: Provenance
  interpretation: string
}

type AnnEvaluation =
  | { state: 'unavailable'; reason: string; metrics: null }
  | { state: 'evaluated'; source: string; data_status: string; independence_evidence: string;
      training_rows: number; test_rows: number; limitation: string;
      metrics: Record<string, { mae_kg: number; rmse_kg: number }> }

export interface Allocation {
  truck_id: string
  areas: string[]
  assigned_kg: number
  scheduled_kg: number
  scheduled_km: number
  unscheduled_kg: number
  capacity_kg: number
  trip_count: number
  daily_range_km: number
  remaining_range_km: number
}

interface PlanExplanation {
  ga_convergence: number[]
  ga_objective: 'egp' | 'distance_surrogate' | null
  ga_truck_estimates: GATruckEstimate[]
  assignment_diagnostics: Allocation[]
  trips: { truck_id: string; trip: number; stops: Trip['stops']; distance_km: number;
    solver: 'aco' | 'nearest_neighbor'; aco: ACOTrace | null }[]
  reasons: PlanIssue[]
  interpretation: string
}

interface AdditionalResponses {
  'POST /ann/explainability': AnnExplanation
  'GET /ann/evaluation': AnnEvaluation
  'GET /runs/{run_id}/explainability': PlanExplanation
}
type ResponseFor<R extends Route> = R extends keyof AdditionalResponses
  ? AdditionalResponses[R]
  : Routes[R]['response']

interface RequestOptions {
  params?: Record<string, string | number>
  query?: Record<string, string>
  signal?: AbortSignal
}

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

export function apiPath(path: string, params: RequestOptions['params'] = {}, query?: RequestOptions['query']) {
  const url = path.replace(/\{(\w+)\}/g, (_, key: string) => {
    const value = params[key]
    if (value === undefined) throw new Error(`Missing API path parameter ${key}`)
    return encodeURIComponent(value)
  })
  return '/api/v1' + url + (query ? '?' + new URLSearchParams(query).toString() : '')
}

export async function api<R extends Route>(
  route: R, options: RequestOptions & ParametersFor<R>,
): Promise<ResponseFor<R>> {
  const [method, path] = route.split(' ', 2)
  const hasBody = options.body !== undefined
  const response = await fetch(apiPath(path, options.params, options.query), {
    method,
    signal: options.signal,
    headers: { Accept: 'application/json', ...(hasBody ? { 'Content-Type': 'application/json' } : {}) },
    body: hasBody ? JSON.stringify(options.body) : undefined,
  }).catch((error: unknown) => {
    if (options.signal?.aborted) throw error
    throw new ApiError(0, 'api_unreachable', 'Could not reach FastAPI. Check that the local API and its frontend proxy are running.')
  })
  const contentIsJson = response.headers.get('content-type')?.includes('application/json')
  if (!response.ok) {
    const body = contentIsJson ? await response.json().catch(() => null) : null
    const detail = body?.error
    const fields: { location: (number | string)[]; message: string }[] = detail?.fields ?? []
    const message = detail?.message ?? (response.status >= 500
      ? 'FastAPI could not serve this request. Check the local API terminal.'
      : `The request failed (HTTP ${response.status}).`)
    throw new ApiError(response.status, detail?.code ?? 'http_error',
      [message, ...fields.map((field) => `${field.location.join('.')} · ${field.message}`)].join(' '))
  }
  if (!contentIsJson) throw new ApiError(response.status, 'unexpected_response', 'The server returned an unexpected response. Check the local API proxy.')
  return response.json() as Promise<ResponseFor<R>>
}

export const healthQuery = queryOptions({
  queryKey: ['health'],
  queryFn: ({ signal }) => api('GET /health', { signal }),
  staleTime: 30_000,
})
export const datasetQuery = (mode: 'reference' | 'fixture' = 'reference') => queryOptions({
  queryKey: ['dataset', mode],
  queryFn: ({ signal }) => api('GET /dataset', { signal, query: { mode } }),
  staleTime: 300_000,
})
export const fleetQuery = (mode: 'reference' | 'fixture' = 'reference') => queryOptions({
  queryKey: ['fleet', mode],
  queryFn: ({ signal }) => api('GET /fleet', { signal, query: { mode } }),
  staleTime: 300_000,
})
export const runGeometryQuery = (runId: string | undefined) => queryOptions({
  queryKey: ['runs', runId, 'geometry'],
  queryFn: ({ signal }) => api('GET /runs/{run_id}/geometry', { params: { run_id: runId! }, signal }),
  enabled: !!runId,
  staleTime: Infinity,
})
export const planExplanationQuery = (runId: string | undefined) => queryOptions({
  queryKey: ['runs', runId, 'explainability'],
  queryFn: ({ signal }) => api('GET /runs/{run_id}/explainability', { params: { run_id: runId! }, signal }),
  enabled: !!runId,
  staleTime: Infinity,
})
