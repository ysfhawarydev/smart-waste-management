import { Slot } from '@radix-ui/react-slot'
import { cva } from 'class-variance-authority'
import type { VariantProps } from 'class-variance-authority'
import { AlertTriangle, ChevronDown, LoaderCircle, MapPin, OctagonAlert } from 'lucide-react'
import { useId, useState } from 'react'
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from 'react'
import { ApiError } from '../api/client'
import { modeLabels, runMode, runState } from '../format'
import type { RunSnapshot } from '../workspace'

const buttonStyles = cva('button', {
  variants: { variant: { primary: 'button-primary', secondary: 'button-secondary', quiet: 'button-quiet' } },
  defaultVariants: { variant: 'secondary' },
})

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonStyles> {
  asChild?: boolean
}
export function Button({ asChild, variant, className, type = 'button', ...props }: ButtonProps) {
  const Component = asChild ? Slot : 'button'
  return <Component className={buttonStyles({ variant, className })} {...(!asChild && { type })} {...props} />
}

export function PageTitle({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return <div className="page-title"><div><h1>{title}</h1><p>{description}</p></div>{action}</div>
}

export function Panel({ title, description, action, children, className = '' }: {
  title: string; description?: string; action?: ReactNode; children: ReactNode; className?: string
}) {
  const id = useId()
  return <section className={`panel ${className}`} aria-labelledby={id}>
    <div className="panel-header">
      <div><h2 id={id}>{title}</h2>{description && <p>{description}</p>}</div>{action}
    </div>
    {children}
  </section>
}

export function Pill({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'good' | 'warn' | 'bad' | 'dark' }) {
  return <span className={`pill tone-${tone}`}>{children}</span>
}

export function Notice({ children, tone = 'info' }: { children: ReactNode; tone?: 'info' | 'warn' | 'error' }) {
  const Icon = tone === 'info' ? MapPin : tone === 'warn' ? AlertTriangle : OctagonAlert
  return <div className={`notice notice-${tone}`} role={tone === 'error' ? 'alert' : undefined}>
    <Icon size={16} aria-hidden="true" /><div>{children}</div>
  </div>
}

export function ErrorNotice({ error, retry }: { error: unknown; retry?: () => void }) {
  const message = error instanceof Error ? error.message : 'The request could not be completed.'
  return <Notice tone="error">
    {message}
    {error instanceof ApiError && <span className="error-code">{error.code}</span>}
    {retry && <Button onClick={retry} className="error-retry">Retry</Button>}
  </Notice>
}

export function Loading({ children = 'Loading data…' }: { children?: ReactNode }) {
  return <p className="loading" role="status"><LoaderCircle size={16} aria-hidden="true" />{children}</p>
}

export function Empty({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return <div className="empty"><strong>{title}</strong><p>{children}</p>{action}</div>
}

export function Table({ columns, rows, label }: { columns: string[]; rows: ReactNode[][]; label: string }) {
  if (!rows.length) return <Empty title="No records">There are no rows for this selection.</Empty>
  return <div className="table-scroll" role="region" aria-label={label} tabIndex={0}>
    <table aria-label={label}>
      <thead><tr>{columns.map((column) => <th key={column} scope="col">{column}</th>)}</tr></thead>
      <tbody>{rows.map((row, index) => <tr key={index}>{row.map((cell, i) => i === 0
        ? <th scope="row" key={i}>{cell}</th>
        : <td key={i}>{cell}</td>)}</tr>)}</tbody>
    </table>
  </div>
}

export function MetricStrip({ items }: { items: { label: string; value: string | number; unit?: string; detail?: string }[] }) {
  return <dl className="metrics">{items.map(({ label, value, unit, detail }) => <div key={label}>
    <dt>{label}</dt><dd>{value}{unit && value !== '—' && <small>{unit}</small>}</dd>
    {detail && <dd className="metric-detail">{detail}</dd>}
  </div>)}</dl>
}

export function Select({ label, children, ...props }: SelectHTMLAttributes<HTMLSelectElement> & { label: string }) {
  const labelId = useId()
  return <label className="field"><span id={labelId}>{label}</span><span className="select-wrap">
    <select aria-labelledby={labelId} {...props}>{children}</select><ChevronDown size={15} aria-hidden="true" />
  </span></label>
}

export function Input({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return <label className="field"><span>{label}</span><input {...props} /></label>
}

export function RunBanner({ snapshot }: { snapshot: RunSnapshot }) {
  const { run } = snapshot
  const { result } = run
  const stateTone = result.state === 'completed' ? 'good' : result.state === 'invalid' ? 'bad' : 'warn'
  return <div className="run-banner">
    <div><span className="mono">RUN {run.run_id.slice(0, 8)}</span><strong>{modeLabels[runMode(result)]}</strong>
      <span className="muted">
        {[result.demand.day_type, result.demand.reference_date, `Seed ${result.seed}`].filter(Boolean).join(' · ')}
      </span></div>
    <Pill tone={stateTone}>{runState(result.state)}</Pill>
  </div>
}

export function Issues({ issues }: { issues: { code: string; message: string }[] }) {
  if (!issues.length) return null
  return <ul className="issue-list">{issues.map((issue, index) => <li key={`${issue.code}-${index}`}>
    <strong>{issue.message}</strong><span className="mono">{issue.code}</span>
  </li>)}</ul>
}

export function Disclosure({ title, children, className = '', defer = false }: {
  title: string; children: ReactNode; className?: string; defer?: boolean
}) {
  const [opened, setOpened] = useState(false)
  return <details className={`disclosure ${className}`} onToggle={defer ? (event) => {
    if (event.currentTarget.open) setOpened(true)
  } : undefined}>
    <summary>{title}<ChevronDown size={17} aria-hidden="true" /></summary>
    <div className="disclosure-content">{(!defer || opened) && children}</div>
  </details>
}

export function ChoiceStrip<T extends string>({ label, options, value, onChange }: {
  label: string; options: { value: T; label: string }[]; value: T; onChange: (next: T) => void
}) {
  return <div className="choice-strip" role="group" aria-label={label}>
    {options.map((item) => <button type="button" key={item.value} aria-pressed={value === item.value}
      onClick={() => onChange(item.value)}>{item.label}</button>)}
  </div>
}

export function Meter({ label, value, caption }: { label: string; value: number | null; caption: ReactNode }) {
  return <div className="meter">
    <div><span>{label}</span><strong>{caption}</strong></div>
    {value != null && <progress value={Math.min(100, Math.max(0, value))} max="100" aria-label={label} />}
  </div>
}
