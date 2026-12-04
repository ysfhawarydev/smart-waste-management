import type { Area, ScenarioRequest, Truck, TruckChange } from './api/schema.generated'
import type { DayType, Mode } from './format'
import { isAnn, runMode } from './format'
import type { RunSnapshot } from './workspace'

type TruckDraft = { active?: boolean; capacity?: string; range?: string }
export interface ScenarioDraft {
  mode: Mode
  day: DayType
  date: string
  seed: string
  scale: string
  areas: Record<string, string>
  trucks: Record<string, TruckDraft>
}

export function makeDraft(snapshot: RunSnapshot | null): ScenarioDraft {
  const request = snapshot?.request
  const scenario = request?.scenario
  return {
    mode: scenario?.mode ?? 'ann_fixture',
    day: scenario?.day_type ?? 'Weekday',
    date: scenario?.reference_date ?? '',
    seed: String(request?.seed ?? 42),
    scale: String(scenario?.demand_multiplier ?? 1),
    areas: Object.fromEntries((scenario?.areas ?? []).map((area) => [area.area_id, String(area.multiplier)])),
    trucks: Object.fromEntries((scenario?.trucks ?? []).map((truck) => [truck.truck_id, {
      active: truck.active ?? undefined,
      capacity: truck.capacity_kg == null ? undefined : String(truck.capacity_kg),
      range: truck.max_range_km == null ? undefined : String(truck.max_range_km),
    }])),
  }
}

export function buildScenario(draft: ScenarioDraft, areas: Area[], trucks: Truck[]) {
  const changes = trucks.flatMap((truck): TruckChange[] => {
    const edit = draft.trucks[truck.truck_id]
    if (!edit) return []
    const value: TruckChange = { truck_id: truck.truck_id }
    if (edit.active !== undefined && edit.active !== truck.active) value.active = edit.active
    if (edit.capacity !== undefined && Number(edit.capacity) !== truck.capacity_kg) value.capacity_kg = Number(edit.capacity)
    if (edit.range !== undefined && Number(edit.range) !== truck.max_range_km) value.max_range_km = Number(edit.range)
    return Object.keys(value).length > 1 ? [value] : []
  })
  const request: ScenarioRequest = {
    scenario: {
      mode: draft.mode,
      ...(isAnn(draft.mode) ? { day_type: draft.day } : {}),
      ...(draft.mode === 'reference' && draft.date ? { reference_date: draft.date } : {}),
      demand_multiplier: Number(draft.scale),
      areas: areas.flatMap(({ area_id }) => {
        const scale = Number(draft.areas[area_id] ?? 1)
        return scale !== 1 ? [{ area_id, multiplier: scale }] : []
      }),
      trucks: changes,
    },
    seed: Number(draft.seed),
  }
  const fleet = trucks.map((truck) => {
    const edit = changes.find((item) => item.truck_id === truck.truck_id)
    return edit ? { ...truck, active: edit.active ?? truck.active, capacity_kg: edit.capacity_kg ?? truck.capacity_kg,
      max_range_km: edit.max_range_km ?? truck.max_range_km } : truck
  })
  return { request, fleet }
}

export function comparable(current: RunSnapshot, baseline: RunSnapshot) {
  const a = current.run.result
  const b = baseline.run.result
  return runMode(a) === runMode(b)
    && a.matrix_provenance.source === b.matrix_provenance.source
    && a.matrix_provenance.sha256 === b.matrix_provenance.sha256
    && a.demand.provenance.sha256 === b.demand.provenance.sha256
}
