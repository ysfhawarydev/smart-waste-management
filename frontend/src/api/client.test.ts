import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, apiPath } from './client'

afterEach(() => vi.unstubAllGlobals())

describe('FastAPI transport', () => {
  it('encodes run identity and history query values', () => {
    expect(apiPath('/runs/{run_id}/geometry', { run_id: 'a/b' })).toBe('/api/v1/runs/a%2Fb/geometry')
    expect(apiPath('/dataset/history', {}, { area_id: 'A1' })).toBe('/api/v1/dataset/history?area_id=A1')
    expect(() => apiPath('/runs/{run_id}/geometry')).toThrow('Missing API path parameter')
  })

  it('passes FastAPI validation details and never treats a 503 as success', async () => {
    const fetcher = vi.fn(async () => Response.json({ error: {
      code: 'gis_manifest_missing', message: 'GIS bundle missing.', fields: [],
    } }, { status: 503 }))
    vi.stubGlobal('fetch', fetcher)
    await expect(api('POST /scenarios', { body: { scenario: { mode: 'ann', day_type: 'Weekday' } } }))
      .rejects.toMatchObject({ status: 503, code: 'gis_manifest_missing', message: 'GIS bundle missing.' })
    expect(fetcher).toHaveBeenCalledWith('/api/v1/scenarios', expect.objectContaining({
      method: 'POST', body: '{"scenario":{"mode":"ann","day_type":"Weekday"}}',
    }))
  })

  it('distinguishes an offline API and an HTML proxy fallback', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    await expect(api('GET /health', {})).rejects.toMatchObject({ code: 'api_unreachable' })
    vi.stubGlobal('fetch', vi.fn(async () => new Response('<html></html>', { headers: { 'content-type': 'text/html' } })))
    await expect(api('GET /health', {})).rejects.toMatchObject({ code: 'unexpected_response' })
  })
})
