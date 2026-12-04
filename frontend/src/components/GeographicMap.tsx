import { useEffect, useEffectEvent, useMemo, useRef, useState } from 'react'
import type { FeatureCollection, LineString } from 'geojson'
import { LngLatBounds, Map as LibreMap, Marker } from 'maplibre-gl'
import type { GeoJSONSource } from 'maplibre-gl'
import { LocateFixed, Minus, Plus, RotateCcw } from 'lucide-react'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { AreaDemand, RunGeometry, Trip } from '../api/schema.generated'
import { number, truckColor } from '../format'
import { tripKey } from '../playback'
import type { FrameSubscription } from '../playback'

type Coordinate = [number, number]
type Props = {
  geometry: RunGeometry
  trips: Trip[]
  area?: string
  onArea?: (id: string) => void
  onFailure: (failed: boolean) => void
  tilted: boolean
  showRoutes: boolean
  demand: AreaDemand[]
  reduceMotion: boolean
  playback?: FrameSubscription
}

function alongLine(coordinates: Coordinate[]) {
  let length = 0
  const segments = coordinates.slice(1).map((to, index) => {
    const from = coordinates[index]
    const start = length
    const latitude = (from[1] + to[1]) * Math.PI / 360
    length += Math.hypot((to[0] - from[0]) * Math.cos(latitude), to[1] - from[1])
    return { from, to, start, end: length }
  })
  return (fraction: number): Coordinate => {
    const target = length * fraction
    const segment = segments.find((item) => target < item.end)
    if (!segment) return coordinates[coordinates.length - 1]
    const t = (target - segment.start) / (segment.end - segment.start)
    return [segment.from[0] + (segment.to[0] - segment.from[0]) * t,
      segment.from[1] + (segment.to[1] - segment.from[1]) * t]
  }
}

export default function GeographicMap({ geometry, trips, area, onArea, onFailure, tilted, showRoutes, demand, reduceMotion, playback }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const instance = useRef<LibreMap | null>(null)
  const markerElements = useRef(new Map<string, HTMLElement>())
  const chooseArea = useEffectEvent((id: string) => onArea?.(id === area ? '' : id))
  const interactive = !!onArea
  const [loaded, setLoaded] = useState(false)
  const positions = useMemo(() => new Map(geometry.points.map((point) => [
    point.node_id, [point.longitude, point.latitude] as Coordinate,
  ])), [geometry.points])
  const selected = useMemo(() => {
    const keys = new Set(trips.map(tripKey))
    return geometry.trips.filter((trip) => keys.has(`${trip.truck_id}/${trip.trip_index}`))
  }, [geometry.trips, trips])
  const lines = useMemo<FeatureCollection<LineString>>(() => ({
    type: 'FeatureCollection',
    features: selected.flatMap((trip) => trip.legs.flatMap((item) => item.coordinates ? [{
      type: 'Feature' as const,
      properties: { color: truckColor(trip.truck_id) },
      geometry: { type: 'LineString' as const, coordinates: item.coordinates },
    }] : [])),
  }), [selected])

  useEffect(() => {
    if (!host.current) return
    const container = host.current
    let map: LibreMap | undefined
    let observer: ResizeObserver | undefined
    const fail = () => onFailure(true)
    try {
      const current = new LibreMap({
        container,
        style: { version: 8, sources: {}, layers: [
          { id: 'field', type: 'background', paint: { 'background-color': '#203730' } },
        ] },
        attributionControl: false,
        maxZoom: 18,
        dragRotate: false,
        pitchWithRotate: false,
        scrollZoom: false,
      })
      map = current
      instance.current = current
      current.on('error', fail)
      current.on('webglcontextlost', fail)
      current.once('load', () => {
        current.addSource('roads', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
        current.addLayer({
          id: 'routed-legs', type: 'line', source: 'roads',
          paint: { 'line-color': ['get', 'color'], 'line-width': 3, 'line-opacity': .95 },
        })
        setLoaded(true)
      })
      observer = new ResizeObserver(() => current.resize())
      observer.observe(container)
      return () => { observer?.disconnect(); current.remove(); instance.current = null }
    } catch {
      observer?.disconnect()
      map?.remove()
      instance.current = null
      const timer = window.setTimeout(fail, 0)
      return () => window.clearTimeout(timer)
    }
  }, [onFailure])

  useEffect(() => {
    const map = instance.current
    if (!map || !loaded) return
    const values = new Map(demand.map((item) => [item.area_id, item.waste_kg]))
    const max = Math.max(1, ...values.values())
    const elements = markerElements.current
    const markers = Array.from(positions, ([id, coordinates]) => {
      const selectable = interactive && id !== 'TRANSFER'
      const marker = document.createElement(selectable ? 'button' : 'span')
      marker.className = 'geo-marker'
      marker.dataset.depot = String(id === 'TRANSFER')
      marker.textContent = id
      if (selectable) {
        marker.setAttribute('type', 'button')
        marker.setAttribute('aria-label', `Filter routes by area ${id}`)
        marker.onclick = () => chooseArea(id)
      }
      const kg = values.get(id)
      if (kg != null) {
        const bar = document.createElement('span')
        bar.className = 'geo-demand'
        bar.style.height = `${72 * kg / max}px`
        bar.setAttribute('aria-hidden', 'true')
        marker.title = `${id} · ${number(kg, 2)} kg/day`
        marker.append(bar)
      }
      elements.set(id, marker)
      return new Marker({ element: marker }).setLngLat(coordinates).addTo(map)
    })
    return () => {
      markers.forEach((marker) => marker.remove())
      elements.clear()
    }
  }, [demand, interactive, loaded, positions])

  useEffect(() => {
    for (const [id, marker] of markerElements.current) {
      if (marker.tagName === 'BUTTON') marker.setAttribute('aria-pressed', String(id === area))
    }
  }, [area, demand, interactive, loaded, positions])

  useEffect(() => {
    const map = instance.current
    if (!map || !loaded) return
    const roads = map.getSource('roads') as GeoJSONSource | undefined
    roads?.setData(lines)
    map.setLayoutProperty('routed-legs', 'visibility', showRoutes ? 'visible' : 'none')
  }, [lines, loaded, showRoutes])

  useEffect(() => {
    const map = instance.current
    if (!map || !loaded) return
    fit(map, positions.values(), 0)
  }, [loaded, positions])

  useEffect(() => {
    if (!loaded) return
    instance.current?.easeTo({ pitch: tilted ? 55 : 0, duration: reduceMotion ? 0 : 650 })
  }, [loaded, reduceMotion, tilted])

  useEffect(() => {
    const map = instance.current
    if (!map || !loaded || !playback) return
    const paths = new Map(selected.map((trip) => [
      `${trip.truck_id}/${trip.trip_index}`, trip.legs.map((leg) => leg.coordinates && alongLine(leg.coordinates)),
    ]))
    const element = document.createElement('span')
    element.className = 'geo-playback'
    element.setAttribute('aria-hidden', 'true')
    const marker = new Marker({ element })
    let placed = false
    const unsubscribe = playback((frame) => {
      const path = frame.legIndex === undefined ? null : paths.get(tripKey(frame.trip))?.[frame.legIndex]
      const point = path ? path(frame.fraction) : positions.get(frame.node)
      if (!point) return
      marker.setLngLat(point)
      if (!placed) { marker.addTo(map); placed = true }
    })
    return () => { unsubscribe(); marker.remove() }
  }, [loaded, playback, positions, selected])

  const duration = reduceMotion ? 0 : 420
  function fitSelection() {
    const map = instance.current
    const point = area && positions.get(area)
    const visited = trips.flatMap((trip) => [trip.departure_depot, ...trip.stops.map((stop) => stop.area_id), trip.return_depot])
      .map((id) => positions.get(id)).filter((coordinate) => coordinate !== undefined)
    const coordinates = point ? [point] : [...visited, ...lines.features.flatMap((feature) => feature.geometry.coordinates as Coordinate[])]
    if (map) fit(map, coordinates.length ? coordinates : positions.values(), duration)
  }

  return <div className="geo-frame">
    {loaded && <div className="atlas-tools geo-action-rail" role="group" aria-label="Geographic camera">
      <button type="button" aria-label="Zoom in on GIS map" onClick={() => instance.current?.zoomIn({ duration })}><Plus size={17} /></button>
      <button type="button" aria-label="Zoom out on GIS map" onClick={() => instance.current?.zoomOut({ duration })}><Minus size={17} /></button>
      <button type="button" onClick={fitSelection}><LocateFixed size={16} />Fit selection</button>
      <button type="button" onClick={() => { if (instance.current) fit(instance.current, positions.values(), duration) }}><RotateCcw size={16} />Reset view</button>
    </div>}
    <div className="maplibre-host" ref={host} role="region" aria-label="MapLibre map of supplied GIS points and directed road legs" />
    {!loaded && <p className="network-fallback" role="status">Opening supplied GIS layers…</p>}
    <p className="network-fallback">Verified local points and available directed road legs</p>
  </div>
}

function fit(map: LibreMap, points: Iterable<Coordinate>, duration: number) {
  const bounds = new LngLatBounds()
  for (const point of points) bounds.extend(point)
  if (!bounds.isEmpty()) map.fitBounds(bounds, { padding: 44, duration, maxZoom: 16, pitch: map.getPitch() })
}
