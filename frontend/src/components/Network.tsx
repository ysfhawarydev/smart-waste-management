import { lazy, memo, Suspense, useEffect, useId, useMemo, useRef, useState } from 'react'
import { LocateFixed, Minus, Network as NetworkIcon, Plus } from 'lucide-react'
import type { AreaDemand, RunGeometry, Trip } from '../api/schema.generated'
import { number, truckColor } from '../format'
import type { FrameSubscription } from '../playback'
import { useReducedMotion } from 'framer-motion'
import { Pill } from './ui'

const GeographicMap = lazy(() => import('./GeographicMap'))
export const depot = 'TRANSFER'

function position(index: number, count: number) {
  const angle = (index / count) * 2 * Math.PI - Math.PI / 2
  return { x: 350 + Math.cos(angle) * 225, y: 180 + Math.sin(angle) * 115 }
}

export function VehicleChip({ id }: { id: string }) {
  return <span className="vehicle-chip"><i className="swatch" style={{ background: truckColor(id) }} />{id}</span>
}

type Point = { x: number; y: number }
const noTrips: Trip[] = []
const noDemand: AreaDemand[] = []

function bend(from: Point, to: Point) {
  return { x: (from.x + to.x) / 2 + (to.y - from.y) * .16, y: (from.y + to.y) / 2 - (to.x - from.x) * .16 }
}

export function Schematic({ nodes, trips, ring, area, onArea, zoom, tilted, demand, showDemand, showRoutes, fit, playback }: {
  nodes: string[]; trips: Trip[]; ring: boolean; area?: string; onArea?: (id: string) => void; zoom: number
  tilted: boolean; demand: AreaDemand[]; showDemand: boolean; showRoutes: boolean; fit: boolean; playback?: FrameSubscription
}) {
  const diagramId = useId()
  const actor = useRef<SVGGElement>(null)
  const plotted = useMemo(() => [...new Set([depot, ...nodes, ...trips.flatMap((trip) => trip.stops.map((stop) => stop.area_id))])], [nodes, trips])
  const layout = useMemo(() => new Map(plotted.map((id, index) => {
    const point = position(index, plotted.length)
    return [id, tilted ? { x: point.x, y: 205 + (point.y - 180) * .61 } : point]
  })), [plotted, tilted])
  const active = new Set(trips.flatMap((trip) => trip.stops.map((stop) => stop.area_id)))
  const vehicles = [...new Set(trips.map((trip) => trip.truck_id))]
  const legs = showRoutes ? [...new Map(trips.flatMap((trip) => trip.legs.map((leg) => [
    `${trip.truck_id}/${leg.origin}/${leg.destination}`, { ...leg, truck: trip.truck_id },
  ] as const))).values()] : []
  const demandById = new Map(demand.map((entry) => [entry.area_id, entry.waste_kg]))
  const maxDemand = Math.max(1, ...demandById.values())
  const focus = fit ? (area ? [area] : [depot, ...active]).map((id) => layout.get(id)).filter((point) => point !== undefined) : []
  const scale = focus.length ? Math.min(1.8, 700 / (Math.max(...focus.map((p) => p.x)) - Math.min(...focus.map((p) => p.x)) + 150),
    360 / (Math.max(...focus.map((p) => p.y)) - Math.min(...focus.map((p) => p.y)) + 140)) : zoom
  const center = focus.length ? {
    x: (Math.min(...focus.map((p) => p.x)) + Math.max(...focus.map((p) => p.x))) / 2,
    y: (Math.min(...focus.map((p) => p.y)) + Math.max(...focus.map((p) => p.y))) / 2 - (showDemand ? 24 : 0),
  } : zoom > 1 && area ? layout.get(area) : undefined
  const width = 700 / scale
  const height = 360 / scale
  const left = Math.min(700 - width, Math.max(0, (center?.x ?? 350) - width / 2))
  const top = Math.min(360 - height, Math.max(0, (center?.y ?? 180) - height / 2))

  useEffect(() => playback?.((frame) => {
    const to = layout.get(frame.node)
    if (!to || !actor.current) return
    const from = frame.leg && layout.get(frame.leg.origin)
    const t = frame.fraction
    const control = from && bend(from, to)
    const point = from && control ? {
      x: (1 - t) ** 2 * from.x + 2 * (1 - t) * t * control.x + t ** 2 * to.x,
      y: (1 - t) ** 2 * from.y + 2 * (1 - t) * t * control.y + t ** 2 * to.y,
    } : to
    actor.current.setAttribute('transform', `translate(${point.x},${point.y})`)
  }), [layout, playback])

  return <svg className="diagram" viewBox={`${left} ${top} ${width} ${height}`} role={onArea ? 'group' : 'img'}
    aria-label={ring ? 'Synthetic ring topology diagram' : 'Schematic depot and collection stops'}>
    <defs>
      {vehicles.map((id) => <marker key={id} id={`${diagramId}-${id}`} markerWidth="6" markerHeight="6"
        refX="19" refY="3" orient="auto" viewBox="0 0 6 6">
        <path d="M 0 0 L 6 3 L 0 6 z" fill={truckColor(id)} />
      </marker>)}
    </defs>
    <g aria-hidden="true" className="frame-line">
      <path d="M71 88V46h54 M575 46h54v42 M71 272v42h54 M575 314h54v-42" />
      <path d="M350 145v70 M315 180h70" />
      <circle cx="350" cy="180" r="20" />
    </g>
    {ring && <polygon className="base-ring" points={plotted.map((id) => {
      const p = layout.get(id)!
      return `${p.x},${p.y}`
    }).join(' ')} />}
    {legs.map((leg) => {
      const from = layout.get(leg.origin)
      const to = layout.get(leg.destination)
      if (!from || !to) return null
      const { x: cx, y: cy } = bend(from, to)
      return <path key={`${leg.truck}-${leg.origin}-${leg.destination}`}
        d={`M${from.x},${from.y} Q${cx},${cy} ${to.x},${to.y}`}
        fill="none" stroke={truckColor(leg.truck)} strokeWidth="2" opacity=".86"
        markerEnd={`url(#${diagramId}-${leg.truck})`} />
    })}
    {showDemand && plotted.filter((id) => demandById.has(id)).map((id) => {
      const { x, y } = layout.get(id)!
      const kg = demandById.get(id)!
      const height = 63 * kg / maxDemand
      return <g key={id} className="demand-column" transform={`translate(${x},${y - 24})`}>
        <title>{id} · {number(kg, 2)} kg/day</title>
        <path d={`M-10 0V${-height}H10V0Z`} fill="#54a78c" />
        {tilted && <path d={`M10 0l6 -5v${-height}l-6 5Z M-10 ${-height}l6 -5h20l-6 5Z`} fill="#9fddbd" />}
      </g>
    })}
    {plotted.map((id) => {
      const { x, y } = layout.get(id)!
      if (id === depot) return <g key={id} transform={`translate(${x},${y})`}>
        <rect x="-12" y="-12" width="24" height="24" rx="2" fill="#a9dfbc" transform="rotate(45)" />
        <rect x="-4" y="-4" width="8" height="8" rx="1" fill="#2b5542" />
        <text className="depot-label" textAnchor="middle" y="-25">TRANSFER DEPOT</text>
      </g>
      return <g key={id} transform={`translate(${x},${y})`}
        role={onArea ? 'button' : undefined} tabIndex={onArea ? 0 : undefined}
        aria-label={onArea ? `Filter routes by area ${id}` : undefined}
        aria-pressed={onArea ? area === id : undefined}
        onClick={onArea ? () => onArea(area === id ? '' : id) : undefined}
        onKeyDown={onArea ? (event) => {
          if (event.key !== 'Enter' && event.key !== ' ') return
          event.preventDefault()
          onArea(area === id ? '' : id)
        } : undefined}>
        {onArea && <circle r="31" fill="transparent" />}
        {active.has(id) && <circle r="29" className="node-halo" />}
        <circle r="22" className={area === id ? 'node-disc selected' : 'node-disc'} />
        <text textAnchor="middle" dominantBaseline="central">{id}</text>
      </g>
    })}
    {playback && <g ref={actor} aria-hidden="true" className="playback-actor">
      <circle r="14" fill="#fff5c2" stroke="#183b31" strokeWidth="4" />
      <path d="M-6 -4H2L6 0V4H-6Z M-3 4V7 M4 4V7" fill="none" stroke="#183b31" strokeWidth="2" />
    </g>}
  </svg>
}

export interface NetworkProps {
  nodes: string[]
  trips?: Trip[]
  ring?: boolean
  title?: string
  geometry?: RunGeometry
  area?: string
  onArea?: (id: string) => void
  loadingGeometry?: boolean
  advanced?: boolean
  demand?: AreaDemand[]
  playback?: FrameSubscription
}
export const Network = memo(function Network({
  nodes, trips = noTrips, ring = false, title = 'Collection network', geometry, area, onArea, loadingGeometry,
  advanced = false, demand = noDemand, playback,
}: NetworkProps) {
  const [zoom, setZoom] = useState(1)
  const [fit, setFit] = useState(false)
  const [tilted, setTilted] = useState(false)
  const [showDemand, setDemand] = useState(false)
  const [showRoutes, setRoutes] = useState(true)
  const [schematicOnly, setSchematicOnly] = useState(false)
  const [webglFailed, setWebglFailed] = useState(false)
  const reduceMotion = useReducedMotion()
  const geographic = !!geometry?.points.length && !schematicOnly && !webglFailed
  function reset() { setFit(false); setZoom(1); setTilted(false) }
  const vehicleIds = [...new Set(trips.map((trip) => trip.truck_id))].sort()
  const schematic = nodes.length > 0 || trips.length > 0
    ? <div className="schematic-layout">
      <div className="schematic-plot">
        <Schematic nodes={nodes} trips={trips} ring={ring} area={area} onArea={onArea} zoom={zoom} fit={fit} tilted={tilted}
          demand={demand} showDemand={showDemand} showRoutes={showRoutes} playback={playback} />
        <p className="network-detail">{tilted ? 'TILTED NETWORK SCHEMATIC' : ring ? 'SYNTHETIC DIRECTED RING' : 'COLLECTION STOP DIAGRAM'} · NO GEOGRAPHIC SCALE</p>
      </div>
      <div className="map-tools schematic-tools" role="group" aria-label="Schematic controls">
        <button type="button" aria-label="Zoom in" data-tip="Zoom in" disabled={zoom >= 1.6}
          onClick={() => { setFit(false); setZoom((value) => Math.min(1.6, value + .2)) }}><Plus size={17} /></button>
        <button type="button" aria-label="Zoom out" data-tip="Zoom out" disabled={zoom <= 1}
          onClick={() => { setFit(false); setZoom((value) => Math.max(1, value - .2)) }}><Minus size={17} /></button>
        <button type="button" aria-label="Fit schematic" data-tip="Fit schematic"
          onClick={reset}><LocateFixed size={16} /></button>
      </div>
    </div>
    : <div className="network-empty"><p>Collection geometry is unavailable.</p><small>Execute a scenario to populate this workspace.</small></div>
  return <section className="network-panel" aria-label={title}>
    <header className="network-bar">
      <h2><NetworkIcon size={17} aria-hidden="true" />{title}</h2>
      <Pill tone="dark">{loadingGeometry ? 'Checking GIS layers' : geographic
        ? geometry.state === 'available' ? 'Geographic' : 'Geographic · limited layers'
        : 'Schematic'}</Pill>
    </header>
    {advanced && <div className="atlas-tools" role="group" aria-label="Atlas layers">
      <button type="button" aria-pressed={tilted} onClick={() => setTilted(!tilted)}>{geographic ? '3D camera' : 'Tilted schematic'}</button>
      {!!demand.length && <button type="button" aria-pressed={showDemand} onClick={() => setDemand(!showDemand)}>Demand height</button>}
      <button type="button" aria-pressed={showRoutes} onClick={() => setRoutes(!showRoutes)}>Routes</button>
      {!!geometry?.points.length && !webglFailed && <button type="button" aria-pressed={schematicOnly}
        onClick={() => setSchematicOnly(!schematicOnly)}>Schematic</button>}
      {!geographic && <button type="button" onClick={() => setFit(true)} disabled={!area && !trips.length}>Fit selection</button>}
    </div>}
    {webglFailed && <p className="network-fallback" role="status">Map rendering unavailable. Showing the collection schematic.</p>}
    <div className="network-canvas">
      {geographic
        ? <Suspense fallback={<div className="network-empty" role="status">Opening verified GIS layers…</div>}>
          <GeographicMap geometry={geometry} trips={trips} area={area} onArea={onArea} onFailure={setWebglFailed}
            tilted={tilted} showRoutes={showRoutes} demand={showDemand ? demand : noDemand} reduceMotion={!!reduceMotion}
            playback={playback} />
        </Suspense>
        : schematic}
    </div>
    <footer className="network-caption">
      <div className="legend">
        {!geographic && ring && <span><i className="swatch-dashed" /> Ring topology</span>}
        <span>◆ Transfer depot</span>
        {showDemand && !!demand.length && <span>Height ∝ demand (kg/day)</span>}
        {showRoutes && vehicleIds.map((id) => <span key={id}><i className="swatch" style={{ background: truckColor(id) }} />{id}</span>)}

      </div>
      <span>{geographic ? 'Verified local layers' : 'Schematic positions · no geographic scale'}</span>
    </footer>
  </section>
})
