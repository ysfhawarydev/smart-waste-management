import { queryOptions } from '@tanstack/react-query'
import type { Experiment } from './schema.generated'
import methodology from '../../../docs/EXPERIMENT_METHODOLOGY.md?url&no-inline'

const files = import.meta.glob<string>('../../../results/phase3/*/*.{json,csv,html}', {
  eager: true, query: '?url&no-inline', import: 'default',
})

export type Format = 'json' | 'csv' | 'html'
export const formats: Format[] = ['json', 'csv', 'html']

export const archives = [
  { id: 'ann_fixture/baselines', name: 'Four-arm comparison', description: 'Paired assignment and routing baselines', sample: '8-area synthetic roads' },
  { id: 'ann_fixture/prediction', name: 'Forecast / reference replay', description: 'Frozen trips scored against dated reference demand', sample: '8-area synthetic roads' },
  { id: 'ann_fixture/robustness', name: 'Robustness trials', description: 'Demand, availability, payload, range and forecast stresses', sample: '8-area synthetic roads' },
  { id: 'ann_fixture/sensitivity', name: 'ACO sensitivity', description: 'One-factor search parameter sweep', sample: '8-area synthetic roads' },
  { id: 'fixture/baselines', name: 'Directed fixture baseline', description: 'Hand-calculated two-area control', sample: '2-area directed fixture' },
] as const

export type ArchiveId = typeof archives[number]['id']
export const archiveUrl = (id: ArchiveId, format: Format) =>
  files[`../../../results/phase3/${id}.${format}`]

export const archiveQuery = (id: ArchiveId) => queryOptions({
  queryKey: ['archive', id],
  queryFn: async ({ signal }): Promise<Experiment> => {
    const response = await fetch(archiveUrl(id, 'json'), { signal })
    if (!response.ok) throw new Error('The checked-in experiment manifest could not be opened.')
    return response.json()
  },
  staleTime: Infinity,
})

export { methodology }
