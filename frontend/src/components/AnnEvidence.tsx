import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { BrainCircuit, FlaskConical } from 'lucide-react'
import { api } from '../api/client'
import type { AnnExplainRequest } from '../api/schema.generated'
import { number, signed } from '../format'
import type { DayType } from '../format'
import { useWorkspace } from '../workspace'
import Chart from './DeferredChart'
import { Button, Disclosure, ErrorNotice, Loading, Notice, Panel, Select, Table } from './ui'

const multipliers = [.8, .9, 1, 1.1, 1.2]

export function AnnEvidence({ areaId, initialDay = 'Weekday' }: { areaId?: string; initialDay?: DayType }) {
  const { activeJob, runJob } = useWorkspace()
  const [day, setDay] = useState(initialDay)
  const [feature, setFeature] = useState<AnnExplainRequest['feature']>('population')
  const explanation = useMutation({
    mutationFn: (body: AnnExplainRequest) => runJob('Measuring ANN response', () => api('POST /ann/explainability', { body })),
  })
  const response = explanation.data
  const current = response?.area_id === areaId && response?.day_type === day && response.feature === feature ? response : undefined

  return <Panel title="Controlled model response" description="Recorded inference · change one numeric input with area and day type held fixed."
    action={<FlaskConical size={19} aria-hidden="true" />}>
    <p className="prose-note">Inputs are area ID, population, area in km², and weekday or weekend. Predictions are in kg/day. The training targets were synthetic.</p>
    <form className="stack mt-3" onSubmit={(event) => {
      event.preventDefault()
      if (areaId) explanation.mutate({ area_id: areaId, day_type: day, feature, multipliers })
    }}>
      <div className="form-grid">
        <Select label="Day type" value={day} onChange={(event) => setDay(event.target.value as DayType)}>
          <option>Weekday</option><option>Weekend</option>
        </Select>
        <Select label="Input to vary" value={feature} onChange={(event) => setFeature(event.target.value as typeof feature)}>
          <option value="population">Population</option><option value="area_km2">Area (km²)</option>
        </Select>
      </div>
      <div className="action-row"><Button type="submit" variant="primary" disabled={!areaId || !!activeJob}>Evaluate {areaId ?? 'area'} response</Button></div>
    </form>
    {explanation.isPending && <Loading>Measuring model response…</Loading>}
    {explanation.isError && <ErrorNotice error={explanation.error} />}
    {response && !current && <Notice tone="warn">The previous response used different inputs. Evaluate the current selection.</Notice>}
    {current && <div className="stack mt-3">
      <Chart label="Model response by input factor" unit="kg/day" type="line"
        categories={current.observations.map((item) => `×${item.multiplier}`)}
        series={[{ name: 'Prediction', values: current.observations.map((item) => item.prediction_kg) }]} />
      <Disclosure title="Exact input and response values">
        <Table label="Controlled ANN input response" columns={['Factor', 'Input value', 'Prediction kg/day', 'Change kg/day']}
          rows={current.observations.map((item) => [`×${item.multiplier}`, number(item.feature_value, 3),
            number(item.prediction_kg, 2), signed(item.difference_kg)])} />
      </Disclosure>
      <p className="prose-note">{current.interpretation}</p>
    </div>}
    {response && <div className="stack mt-3">
      <h3 className="section-title">Inspected model architecture</h3>
      <p className="prose-note">Layer sequence from the serialized model. Inputs · {response.supported_inputs.join(', ')}.</p>
      <ol className="architecture">{response.architecture.map((layer, index) => <li key={index}>
        <BrainCircuit size={15} aria-hidden="true" /><strong>{layer.type}</strong>
        <small>{[layer.units != null && `${layer.units} units`, layer.activation, layer.batch_shape?.map((value) => value ?? 'batch').join(' × ')].filter(Boolean).join(' · ') || 'Layer'}</small>
      </li>)}</ol>
    </div>}
  </Panel>
}
