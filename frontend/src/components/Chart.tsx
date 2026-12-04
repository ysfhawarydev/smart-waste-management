import { useEffect, useRef } from 'react'
import { init, use as registerCharts } from 'echarts/core'
import type { ComposeOption, EChartsType } from 'echarts/core'
import { BarChart, LineChart } from 'echarts/charts'
import type { BarSeriesOption, LineSeriesOption, ScatterSeriesOption } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import type { GridComponentOption, TooltipComponentOption, LegendComponentOption } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
import { Disclosure, Empty, Table } from './ui'
import { number } from '../format'

registerCharts([BarChart, LineChart, GridComponent, TooltipComponent, LegendComponent, SVGRenderer])

type ChartOptions = ComposeOption<BarSeriesOption | LineSeriesOption | ScatterSeriesOption
  | GridComponentOption | TooltipComponentOption | LegendComponentOption>
type Series = { name: string; values: (number | null)[]; color?: string }
const palette = ['--chart-a', '--chart-b', '--chart-c', '--chart-d', '--chart-e', '--chart-f']

export default function Chart({ label, unit, categories, series, type = 'bar', onSelect }: {
  label: string; unit: string; categories: string[]; series: Series[]; type?: 'bar' | 'line' | 'scatter'; onSelect?: (category: string) => void
}) {
  const host = useRef<HTMLDivElement>(null)
  const instance = useRef<EChartsType | null>(null)
  const hasData = categories.length > 0 && series.some((item) => item.values.some((value) => value !== null))

  useEffect(() => {
    if (!hasData || !host.current) return
    const chart = init(host.current, undefined, { renderer: 'svg' })
    instance.current = chart
    const observer = new ResizeObserver(() => { if (!chart.isDisposed()) chart.resize() })
    observer.observe(host.current)
    return () => { observer.disconnect(); chart.dispose(); instance.current = null }
  }, [hasData])

  useEffect(() => {
    const chart = instance.current
    if (!chart) return
    const apply = () => {
      if (!host.current || chart.isDisposed()) return
      const styles = getComputedStyle(host.current)
      const color = (name: string) => styles.getPropertyValue(name).trim()
      const axisColor = color('--muted')
      const gridColor = color('--chart-grid')
      const options: ChartOptions = {
        animation: false,
        textStyle: { color: axisColor, fontFamily: 'Geist Variable, system-ui, sans-serif' },
        color: palette.map(color),
        grid: { top: series.length > 1 ? 49 : 28, bottom: 9, left: 8, right: 15, containLabel: true },
        tooltip: { trigger: 'axis', confine: true, renderMode: 'richText', backgroundColor: color('--surface'),
          borderColor: color('--line-strong'), textStyle: { color: color('--ink') },
          valueFormatter: (value: unknown) => `${number(typeof value === 'number' ? value : null, 2)} ${unit}` },
        legend: series.length > 1 ? { type: 'scroll', top: 0, left: 0, pageTextStyle: { color: axisColor }, textStyle: { color: axisColor } } : undefined,
        xAxis: { type: 'category', data: categories, axisLabel: { hideOverlap: true, color: axisColor },
          axisLine: { lineStyle: { color: gridColor } }, boundaryGap: type !== 'line' },
        yAxis: { type: 'value', name: unit, min: type === 'bar' ? 0 : undefined, scale: type !== 'bar',
          axisLabel: { color: axisColor }, splitLine: { lineStyle: { color: gridColor, type: 'dashed' } } },
        series: series.map((item): BarSeriesOption | LineSeriesOption | ScatterSeriesOption => {
          const data = { name: item.name, data: item.values, itemStyle: { color: item.color?.startsWith('--') ? color(item.color) : item.color } }
          if (type === 'bar') return { ...data, type, barMaxWidth: 38, itemStyle: { ...data.itemStyle, borderRadius: [3, 3, 0, 0] } }
          const symbolSize = categories.length > 40 ? 3 : 6
          if (type === 'scatter') return { ...data, type, symbolSize, symbol: 'diamond' }
          return { ...data, type, symbolSize, showSymbol: categories.length <= 25,
            lineStyle: { width: 2 }, areaStyle: { opacity: .08 } }
        }),
      }
      chart.setOption(options, { notMerge: true })
    }
    apply()
    const observer = new MutationObserver(apply)
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => observer.disconnect()
  }, [categories, hasData, series, type, unit])

  useEffect(() => {
    const chart = instance.current
    if (!chart || !onSelect) return
    const select = (event: { name?: string }) => {
      if (event.name && categories.includes(event.name)) onSelect(event.name)
    }
    chart.on('click', 'series', select)
    return () => { if (!chart.isDisposed()) chart.off('click', select) }
  }, [categories, hasData, onSelect])

  if (!hasData) return <Empty title="No chart values">The selected series has no available observations.</Empty>
  return <div className="chart-shell">
    <div className="chart" ref={host} role="img" aria-label={`${label} in ${unit}. Values available in the chart data table.`} />
    <Disclosure title="Chart values"><Table label={label} columns={['Observation', ...series.map((item) => `${item.name} (${unit})`)]}
      rows={categories.map((key, index) => [key, ...series.map((item) => number(item.values[index], 3))])} /></Disclosure>
  </div>
}
