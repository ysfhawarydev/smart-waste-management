import type { Experiment, OptimizationResult, Scenario } from './api/schema.generated'

export const modeLabels = {
  ann: 'ANN · GIS roads',
  reference: 'Reference · GIS roads',
  ann_fixture: 'ANN · synthetic roads',
  fixture: 'Directed test fixture',
} as const

export type Mode = NonNullable<Scenario['mode']>
export type DayType = NonNullable<Scenario['day_type']>
export const isAnn = (mode: Mode) => mode === 'ann' || mode === 'ann_fixture'
export const isFixture = (mode: Mode) => mode === 'fixture' || mode === 'ann_fixture'

const formats = [0, 1, 2, 3].map((maximumFractionDigits) =>
  new Intl.NumberFormat('en', { maximumFractionDigits }))
export const number = (value: number | null | undefined, digits = 1) =>
  value == null || !Number.isFinite(value) ? '—' : formats[digits].format(value)
export const tonnes = (kg: number | null | undefined) => number(kg == null ? kg : kg / 1000, 2)
export const signed = (value: number | null | undefined, digits = 2) =>
  value == null ? '—' : `${value > 0 ? '+' : ''}${number(value, digits)}`

const colors = ['#76dfb4', '#91bafa', '#efc47a', '#eda4be', '#c0aaf0', '#9bd5db']
export const truckColor = (id: string) => {
  const primary = Number(id.match(/^T(\d+)/)?.[1] ?? 1)
  const copy = Number(id.split('_')[1] ?? 1)
  return colors[(primary + copy - 2) % colors.length]
}

export function runMode(result: OptimizationResult): Mode {
  if (result.demand.mode === 'ann' && result.matrix_provenance.kind === 'fixture') return 'ann_fixture'
  return result.demand.mode
}

const stateLabels = { completed: 'Complete', partial: 'Partial plan', unserved: 'Unserved', invalid: 'Invalid plan' }
export const runState = (state: OptimizationResult['state']) => stateLabels[state]
export const humanize = (value: string) => value.replaceAll('_', ' ')
const variantNames: Record<string, string> = {
  'round_robin+nearest_neighbor': 'RR + NN', 'ga+nearest_neighbor': 'GA + NN',
  'round_robin+aco': 'RR + ACO', 'ga+aco': 'GA + ACO',
  reference_ga_aco: 'Reference GA + ACO', ann_ga_aco: 'ANN GA + ACO', baseline: 'Nominal',
}
export const variantLabel = (value: string) => variantNames[value] ?? humanize(value)

export function experimentMode(result: Experiment) {
  const mode = result.manifest.execution_mode
  return typeof mode === 'string' && Object.hasOwn(modeLabels, mode) ? modeLabels[mode as Mode] : 'Unknown execution mode'
}
