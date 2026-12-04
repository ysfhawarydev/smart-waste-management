import { lazy, Suspense } from 'react'
import type { ComponentProps } from 'react'
import { Loading } from './ui'

const Chart = lazy(() => import('./Chart'))

export default function DeferredChart(props: ComponentProps<typeof Chart>) {
  return <Suspense fallback={<Loading>Opening chart…</Loading>}><Chart {...props} /></Suspense>
}
