import { use as registerCharts } from 'echarts/core'
import { ScatterChart } from 'echarts/charts'
import type { ComponentProps } from 'react'
import Chart from './Chart'

registerCharts([ScatterChart])

export default function PairedScatter(props: Omit<ComponentProps<typeof Chart>, 'type'>) {
  return <Chart {...props} type="scatter" />
}
