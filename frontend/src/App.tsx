import { Component, lazy, Suspense, useEffect, useRef, useSyncExternalStore } from 'react'
import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { LazyMotion, MotionConfig, domAnimation, useReducedMotion } from 'framer-motion'
import { div as MotionView } from 'framer-motion/m'
import {
  Activity, Beaker, ChartNoAxesCombined, ClipboardCheck, FileText, FlaskConical,
  LayoutDashboard, Map, MapPin, Moon, Network, Route, Sun, Truck, ChevronDown,
} from 'lucide-react'
import { healthQuery } from './api/client'
import { Button, ErrorNotice, Loading } from './components/ui'
import Overview from './views/Overview'
import { useWorkspace } from './workspace'
import { modeLabels, runMode } from './format'
import { useTheme } from './theme'

const routes = [
  { path: '/overview', label: 'Operations Overview', icon: LayoutDashboard, View: Overview },
  { path: '/intelligence', label: 'Waste Intelligence', icon: ChartNoAxesCombined, View: lazy(() => import('./views/Intelligence')) },
  { path: '/fleet', label: 'Fleet Management', icon: Truck, View: lazy(() => import('./views/Fleet')) },
  { path: '/atlas', label: 'Route Atlas', icon: Map, View: lazy(() => import('./views/Atlas')) },
  { path: '/simulation', label: 'Simulation Lab', icon: FlaskConical, View: lazy(() => import('./views/Simulation')) },
  { path: '/experiments', label: 'Experiment Laboratory', icon: Beaker, View: lazy(() => import('./views/Experiments')) },
  { path: '/reports', label: 'Reports', icon: FileText, View: lazy(() => import('./views/Reports')) },
  { path: '/validation', label: 'System Validation', icon: ClipboardCheck, View: lazy(() => import('./views/Validation')) },
]

const groups = [
  { name: 'Operate', links: routes.slice(0, 4) },
  { name: 'Analyze', links: routes.slice(4, 6) },
  { name: 'Audit', links: routes.slice(6) },
]

const subscribe = (callback: () => void) => {
  window.addEventListener('hashchange', callback)
  return () => window.removeEventListener('hashchange', callback)
}
const address = () => window.location.hash.slice(1)

class ViewBoundary extends Component<{ children: ReactNode }, { error: unknown }> {
  state: { error: unknown } = { error: null }
  static getDerivedStateFromError(error: unknown) { return { error } }
  render() {
    return this.state.error
      ? <ErrorNotice error={this.state.error} retry={() => window.location.reload()} />
      : this.props.children
  }
}

export default function App() {
  const path = useSyncExternalStore(subscribe, address)
  const route = routes.find((item) => item.path === path.split('?')[0]) ?? routes[0]
  const { View } = route
  const { active, activeJob } = useWorkspace()
  const health = useQuery(healthQuery)
  const reduceMotion = useReducedMotion()
  const { theme, toggleTheme } = useTheme()
  const main = useRef<HTMLElement>(null)
  const lastPath = useRef(route.path)

  useEffect(() => {
    document.title = `${route.label} · WasteFlow`
    if (lastPath.current === route.path) return
    lastPath.current = route.path
    window.scrollTo(0, 0)
    main.current?.focus({ preventScroll: true })
  }, [route])

  const state = health.isError ? 'API unavailable' : health.isPending ? 'Checking API' : 'API connected'

  return <MotionConfig reducedMotion="user">
    <a href="#dashboard-content" className="skip-link" onClick={(event) => {
      event.preventDefault()
      main.current?.focus()
    }}>Skip to content</a>
    <div className="workspace">
      <aside className="sidebar">
        <a className="brand" href="#/overview" aria-label="WasteFlow operations overview">
          <span className="brand-icon"><Route size={22} aria-hidden="true" /></span>
          <span><strong>WasteFlow</strong><small>Municipal intelligence</small></span>
        </a>
        <nav aria-label="Workspace views" className="nav">
          {groups.map((group) => <div className="nav-group" key={group.name}>
            <span className="nav-label">{group.name}</span>
            {group.links.map(({ path, label, icon: Icon }) => <a href={`#${path}`} key={path}
              aria-current={route.path === path ? 'page' : undefined}>
              <Icon size={17} aria-hidden="true" /><span>{label}</span>
            </a>)}
          </div>)}
        </nav>
        <label className="mobile-navigation">
          <span>Workspace view</span>
          <select value={route.path} onChange={(event) => { window.location.hash = event.target.value }}>
            {routes.map((item) => <option key={item.path} value={item.path}>{item.label}</option>)}
          </select><ChevronDown size={16} aria-hidden="true" />
        </label>
        <div className="sidebar-foot"><MapPin size={18} aria-hidden="true" /><div>
          <strong>Ibrahimia study district</strong><small>Alexandria, Egypt</small>
        </div></div>
      </aside>
      <div className="desktop-content">
        <header className="topbar">
          <div className="breadcrumbs"><Network size={16} aria-hidden="true" /><span>Ibrahimia</span><span className="slash">/</span><strong>{route.label}</strong></div>
          <div className="topbar-tools">
            <a className="system-link" href="#/validation" aria-label={`${state}. Open System Validation`}>
              <span aria-hidden="true" className={`status-dot ${!health.isError && !health.isPending ? 'status-good' : ''}`} />
              {state}
            </a>
            {health.data && !health.isError && !health.data.gis.ready && <a className="gis-status" href="#/validation">GIS pending</a>}
            <Button className="theme-button" variant="quiet" role="switch" aria-label="Dark theme" aria-checked={theme === 'dark'}
              onClick={toggleTheme} data-tip={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}>
              {theme === 'dark' ? <Sun size={18} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}
            </Button>
          </div>
        </header>
        {activeJob && <div className="job-banner" role="status"><Activity size={15} aria-hidden="true" />{activeJob}…</div>}
        <main ref={main} id="dashboard-content" tabIndex={-1} className="main">
          {active && route.path === '/experiments' && <div className="workspace-run">
            <span>Active run</span><strong>{modeLabels[runMode(active.run.result)]}</strong><code>{active.run.run_id.slice(0, 8)}</code>
            <Button variant="quiet" asChild><a href="#/simulation">Scenario</a></Button>
          </div>}
          <ViewBoundary key={path}>
            <Suspense fallback={<Loading>Opening {route.label}…</Loading>}>
              <LazyMotion features={domAnimation}>
                <MotionView className="view" initial={reduceMotion ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.16 }}>
                  <View />
                </MotionView>
              </LazyMotion>
            </Suspense>
          </ViewBoundary>
        </main>
        <footer className="footer"><span>WasteFlow · University research prototype</span><span>ANN / GA / ACO</span></footer>
      </div>
    </div>
  </MotionConfig>
}
