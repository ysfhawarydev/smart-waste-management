import { createContext, useContext, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from './api/client'
import type { Experiment, ExperimentRequest, RunResponse, ScenarioRequest, Truck } from './api/schema.generated'

export interface RunSnapshot {
  run: RunResponse
  request: ScenarioRequest
  fleet: Truck[]
  savedAt: string
}

interface Workspace {
  active: RunSnapshot | null
  baseline: RunSnapshot | null
  pinBaseline: () => void
  activeJob: string | null
  executeScenario: (request: ScenarioRequest, fleet: Truck[]) => Promise<RunSnapshot>
  executeExperiment: (request: ExperimentRequest) => Promise<Experiment>
  runJob: <T>(label: string, task: () => Promise<T>) => Promise<T>
  experiments: Experiment[]
}

const WorkspaceContext = createContext<Workspace | null>(null)

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient()
  const [active, setActive] = useState<RunSnapshot | null>(null)
  const [baseline, setBaseline] = useState<RunSnapshot | null>(null)
  const [experiments, setExperiments] = useState<Experiment[]>([])
  const [activeJob, setActiveJob] = useState<string | null>(null)
  const inProgress = useRef(false)

  async function runJob<T>(label: string, task: () => Promise<T>): Promise<T> {
    if (inProgress.current) throw new Error('Wait for the active request to finish.')
    inProgress.current = true
    setActiveJob(label)
    try {
      return await task()
    } finally {
      inProgress.current = false
      setActiveJob(null)
      void client.invalidateQueries({ queryKey: ['health'] })
    }
  }

  const executeScenario = (request: ScenarioRequest, fleet: Truck[]) => runJob('Running collection scenario', async () => {
    const run = await api('POST /scenarios', { body: request })
    const snapshot = { run, request, fleet, savedAt: new Date().toISOString() }
    setActive(snapshot)
    return snapshot
  })

  const executeExperiment = (request: ExperimentRequest) => runJob('Running experiment', async () => {
    const result = await api('POST /experiments', { body: request })
    setExperiments((rows) => [result, ...rows.filter((row) => row.experiment_id !== result.experiment_id)].slice(0, 4))
    return result
  })

  return <WorkspaceContext.Provider value={{
    active, baseline, pinBaseline: () => setBaseline(active), activeJob,
    executeScenario, executeExperiment, runJob, experiments,
  }}>{children}</WorkspaceContext.Provider>
}

export function useWorkspace() {
  const workspace = useContext(WorkspaceContext)
  if (!workspace) throw new Error('WasteFlow workspace provider is missing.')
  return workspace
}
