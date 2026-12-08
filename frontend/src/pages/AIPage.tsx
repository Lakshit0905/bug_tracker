import { useQuery } from '@tanstack/react-query'
import { Check, Sparkles, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { aiApi } from '../api/endpoints'
import { PageHeader } from '../components/layout/AppShell'
import { RequireCapability } from '../components/layout/Guards'
import { ButtonLink } from '../components/ui/Button'
import { EmptyState, ErrorState, Pagination, Panel, Skeleton } from '../components/ui/Feedback'
import { useAuth } from '../context/AuthContext'
import { CATEGORY_LABEL, LEVEL_LABEL, dateTime, percent, timeAgo } from '../lib/format'
import type { AIDecision, AIField, AIFieldStats, AIKind, AIStatus, Category, Severity } from '../types/api'

const PROVIDER_LABEL: Record<string, string> = { heuristic: 'Built-in rules', openai: 'Language model (OpenAI-compatible)', disabled: 'Switched off' }
const KIND_LABEL: Record<AIKind, string> = {
  ANALYZE: 'Report analysis',
  CATEGORIZE: 'Category',
  RECOMMEND: 'Triage',
  DUPLICATES: 'Similar bugs',
  SUMMARIZE: 'Summary',
}
const FIELD_LABEL: Record<AIField, string> = {
  CATEGORY: 'Category',
  SEVERITY: 'Severity',
  PRIORITY: 'Priority',
  DUPLICATE: 'Duplicate',
  ASSIGNEE: 'Assignee',
}
const STATUS_TONE: Record<AIStatus, string> = {
  SUCCESS: 'text-success',
  PARTIAL: 'text-warn',
  TIMEOUT: 'text-warn',
  FAILED: 'text-danger',
  DISABLED: 'text-ink-3',
}
const STATUS_TEXT: Record<AIStatus, string> = { SUCCESS: 'Succeeded', PARTIAL: 'Partial', TIMEOUT: 'Timed out', FAILED: 'Failed', DISABLED: 'Off' }

function valueLabel(field: AIField, v: string): string {
  if (field === 'CATEGORY') return CATEGORY_LABEL[v as Category] ?? v
  if (field === 'SEVERITY' || field === 'PRIORITY') return LEVEL_LABEL[v as Severity] ?? v
  if (field === 'DUPLICATE') return v.startsWith('OPENED:') ? v.slice(7) : v // values are bug keys
  return `#${v}`
}

function DecisionChip({ d }: { d: AIDecision }) {
  const Icon = d.accepted ? Check : X
  const text = d.accepted
    ? d.field === 'DUPLICATE'
      ? `Opened ${d.suggested_value}`
      : `${FIELD_LABEL[d.field]} followed`
    : d.field === 'DUPLICATE'
      ? d.final_value === 'CREATED_NEW'
        ? `Reported anyway (${d.suggested_value})`
        : `Opened ${valueLabel(d.field, d.final_value)} instead`
      : d.field === 'ASSIGNEE'
        ? 'Assigned someone else'
        : `${FIELD_LABEL[d.field]}: ${valueLabel(d.field, d.suggested_value)} → ${valueLabel(d.field, d.final_value)}`
  return (
    <li
      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11.5px] ${d.accepted ? 'bg-success-soft text-success' : 'bg-sunken text-ink-2'}`}
      data-testid="ai-decision"
      data-field={d.field}
      data-accepted={d.accepted}
    >
      <Icon className="size-3" aria-hidden />
      <span>{text}</span>
    </li>
  )
}

/** Acceptance rate per suggestion type: one number per row, so a meter + label (not a chart). */
function FieldRow({ f }: { f: AIFieldStats }) {
  const rate = f.acceptance_rate
  return (
    <tr className="border-b border-line last:border-0 [&>td]:px-4 [&>td]:py-2.5" data-testid="ai-field-stats" data-field={f.field}>
      <th scope="row" className="px-4 text-left font-medium">
        {FIELD_LABEL[f.field]}
      </th>
      <td className="tabular-nums">
        {f.accepted} of {f.decisions}
      </td>
      <td>
        {rate === null ? (
          <span className="text-ink-3">No decisions yet</span>
        ) : (
          <span className="flex items-center gap-2">
            <span className="relative h-1.5 w-24 overflow-hidden rounded-full bg-sunken" aria-hidden>
              <span className="absolute inset-y-0 left-0 rounded-full bg-accent" style={{ width: `${Math.round(rate * 100)}%` }} />
            </span>
            <span className="tabular-nums">{percent(rate)}</span>
          </span>
        )}
      </td>
      <td className="hidden tabular-nums text-ink-2 md:table-cell">{f.avg_confidence_accepted === null ? '—' : percent(f.avg_confidence_accepted)}</td>
      <td className="hidden tabular-nums text-ink-2 md:table-cell">{f.avg_confidence_overridden === null ? '—' : percent(f.avg_confidence_overridden)}</td>
    </tr>
  )
}

export function AIAnalysisPage() {
  const { can } = useAuth()
  const everyone = can('reports:view')
  const [page, setPage] = useState(1)
  const status = useQuery({ queryKey: ['ai', 'status'], queryFn: aiApi.status, staleTime: 60_000 })
  const stats = useQuery({ queryKey: ['ai', 'stats'], queryFn: aiApi.stats })
  const log = useQuery({ queryKey: ['ai', 'analyses', page], queryFn: () => aiApi.analyses({ page, page_size: 15 }), placeholderData: (prev) => prev })

  const s = status.data
  const st = stats.data
  const failures = st ? (st.by_status.FAILED ?? 0) + (st.by_status.TIMEOUT ?? 0) : 0

  return (
    <RequireCapability capability={['bug:create', 'reports:view']}>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="AI triage"
          description={everyone ? 'How AI suggestions are being used across the team. People always make the final call.' : 'Your AI suggestions and what you did with them. You always make the final call.'}
          actions={can('bug:create') ? <ButtonLink to="/bugs/new" variant="primary" icon={<Sparkles className="size-3.5" aria-hidden />}>Report with AI assist</ButtonLink> : undefined}
        />

        <Panel title="Service" data-testid="ai-status">
          {status.isError ? (
            <ErrorState error={status.error} onRetry={() => status.refetch()} />
          ) : !s ? (
            <Skeleton className="h-12" />
          ) : (
            <dl className="grid gap-x-8 gap-y-3 text-[13px] sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-ink-3">Provider</dt>
                <dd className="mt-0.5 flex items-center gap-1.5 font-medium" data-testid="ai-provider" data-provider={s.provider} data-available={s.available}>
                  <span className={`size-2 rounded-full ${s.available ? 'bg-success' : 'bg-line-strong'}`} aria-hidden />
                  {PROVIDER_LABEL[s.provider] ?? s.provider}
                  <span className="sr-only">{s.available ? '(available)' : '(unavailable)'}</span>
                </dd>
                {s.model && <dd className="text-[12px] text-ink-3">{s.model}</dd>}
              </div>
              <div>
                <dt className="text-ink-3">Gives up after</dt>
                <dd className="mt-0.5 font-medium tabular-nums">{s.timeout_seconds} s</dd>
                <dd className="text-[12px] text-ink-3">then the form stays manual</dd>
              </div>
              <div>
                <dt className="text-ink-3">Duplicate warning at</dt>
                <dd className="mt-0.5 font-medium tabular-nums">{percent(s.duplicate_threshold)} similarity</dd>
              </div>
              <div>
                <dt className="text-ink-3">Low-confidence flag below</dt>
                <dd className="mt-0.5 font-medium tabular-nums">{percent(s.min_confidence)}</dd>
              </div>
            </dl>
          )}
        </Panel>

        <Panel
          title="Accepted vs overridden"
          bodyClassName="p-0"
          data-testid="ai-stats"
          actions={
            st && (
              <span className="text-[12.5px] text-ink-3 tabular-nums">
                {st.analyses} {st.analyses === 1 ? 'analysis' : 'analyses'}
                {st.avg_latency_ms !== null && `, ${Math.round(st.avg_latency_ms)} ms average`}
                {failures > 0 && `, ${failures} failed or timed out`}
              </span>
            )
          }
        >
          {stats.isError ? (
            <ErrorState error={stats.error} onRetry={() => stats.refetch()} />
          ) : !st ? (
            <Skeleton className="m-4 h-32" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-[12.5px] text-ink-3 [&>th]:px-4 [&>th]:py-2 [&>th]:font-medium">
                    <th scope="col">Suggestion</th>
                    <th scope="col">Followed</th>
                    <th scope="col">Acceptance</th>
                    <th scope="col" className="hidden md:table-cell">Avg confidence, followed</th>
                    <th scope="col" className="hidden md:table-cell">Avg confidence, overridden</th>
                  </tr>
                </thead>
                <tbody>
                  {st.fields.map((f) => (
                    <FieldRow key={f.field} f={f} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        <Panel title={everyone ? 'Recent analyses' : 'Your recent analyses'} bodyClassName="p-0" data-testid="ai-log">
          {log.isError ? (
            <ErrorState error={log.error} onRetry={() => log.refetch()} />
          ) : !log.data ? (
            <div className="flex flex-col gap-2 p-4">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-9" />)}</div>
          ) : log.data.items.length === 0 ? (
            <EmptyState icon={<Sparkles className="size-7" />} title="No AI analyses yet" action={can('bug:create') ? <ButtonLink to="/bugs/new">Report a bug</ButtonLink> : undefined}>
              Press “Suggest from report” while reporting a bug, or “Summarize” on any bug. Each request is listed here with what was done with it.
            </EmptyState>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-[12.5px] text-ink-3 [&>th]:px-4 [&>th]:py-2 [&>th]:font-medium">
                    <th scope="col" className="w-28">When</th>
                    <th scope="col">Request</th>
                    <th scope="col">Outcome</th>
                    <th scope="col" className="hidden lg:table-cell">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {log.data.items.map((a) => (
                    <tr key={a.id} className="border-b border-line align-top last:border-0 [&>td]:px-4 [&>td]:py-2.5" data-testid="ai-log-row" data-kind={a.kind} data-status={a.status}>
                      <td className="text-ink-2" title={dateTime(a.created_at)}>
                        {timeAgo(a.created_at)}
                      </td>
                      <td>
                        <span className="font-medium">{KIND_LABEL[a.kind]}</span>
                        {a.bug_key && a.bug_id && (
                          <>
                            {' for '}
                            <Link to={`/bugs/${a.bug_id}`} className="tabular-nums text-accent underline decoration-accent/50 underline-offset-2 hover:decoration-accent">
                              {a.bug_key}
                            </Link>
                          </>
                        )}
                        {everyone && <span className="block text-[12px] text-ink-3">{a.requested_by}</span>}
                      </td>
                      <td>
                        {a.decisions.length === 0 ? (
                          <span className="text-[12.5px] text-ink-3">{a.kind === 'SUMMARIZE' || a.kind === 'DUPLICATES' ? 'Information only' : a.kind === 'ANALYZE' && !a.bug_id ? 'Not used for a report' : 'No decision yet'}</span>
                        ) : (
                          <ul className="flex flex-wrap gap-1">
                            {a.decisions.map((d) => (
                              <DecisionChip key={d.field} d={d} />
                            ))}
                          </ul>
                        )}
                      </td>
                      <td className="hidden text-[12.5px] lg:table-cell">
                        <span className={STATUS_TONE[a.status]}>{STATUS_TEXT[a.status]}</span>
                        <span className="text-ink-3 tabular-nums"> in {a.latency_ms} ms</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
        {log.data && <Pagination page={page} pageSize={15} total={log.data.total} onPage={setPage} />}
      </div>
    </RequireCapability>
  )
}
