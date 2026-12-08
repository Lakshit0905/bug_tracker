import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FileSearch, Sparkles, UserCheck } from 'lucide-react'
import { aiApi, bugsApi } from '../../api/endpoints'
import { useAuth } from '../../context/AuthContext'
import { LEVEL_LABEL, percent } from '../../lib/format'
import type { AIAnalysis, Bug } from '../../types/api'
import { useInvalidateBug } from '../bugs/BugDetailParts'
import { Button } from '../ui/Button'
import { useToast } from '../ui/Feedback'
import { AINotice, ConfidenceMeter, DuplicateList } from './AIParts'
import { AI_FALLBACK_MESSAGE } from './ReportAssistant'

interface Brief {
  summary: AIAnalysis
  similar: AIAnalysis
}

/** Read-only help on an existing bug. Nothing changes unless the user presses an explicit action button. */
export function BugAIPanel({ bug }: { bug: Bug }) {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const invalidate = useInvalidateBug(bug.id)
  const status = useQuery({ queryKey: ['ai', 'status'], queryFn: aiApi.status, staleTime: 60_000, retry: false })
  const canTriage = (can('bug:assign') || can('bug:set_priority')) && bug.status !== 'CLOSED'

  const brief = useMutation({
    mutationFn: async (): Promise<Brief> => {
      const [summary, similar] = await Promise.all([aiApi.summarize({ bug_id: bug.id }), aiApi.duplicates({ bug_id: bug.id })])
      return { summary, similar }
    },
  })
  const triage = useMutation({ mutationFn: () => aiApi.recommendations({ bug_id: bug.id }) })

  const after = (msg: string) => {
    toast.success(msg)
    invalidate()
    qc.invalidateQueries({ queryKey: ['ai'] })
  }
  const setPriority = useMutation({
    mutationFn: (p: Bug['priority']) => bugsApi.setPriority(bug.id, p),
    onSuccess: (b) => after(`Priority set to ${LEVEL_LABEL[b.priority]}`),
    onError: (e) => toast.error(e),
  })
  const assign = useMutation({
    mutationFn: (id: number) => bugsApi.assign(bug.id, id),
    onSuccess: (b) => after(`Assigned to ${b.assignee?.full_name}`),
    onError: (e) => toast.error(e),
  })

  if (status.data && !status.data.available) return null

  const summary = brief.data?.summary
  const rec = triage.data
  const briefFailed = brief.isError || (summary !== undefined && !summary.available)

  return (
    <section aria-labelledby="bug-ai-title" className="flex flex-col gap-3" data-testid="bug-ai-panel">
      <h2 id="bug-ai-title" className="flex items-center gap-1.5 text-[13px] font-semibold">
        <Sparkles className="size-3.5 text-accent" aria-hidden /> AI assist
      </h2>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" icon={<FileSearch className="size-3.5" aria-hidden />} onClick={() => brief.mutate()} loading={brief.isPending} data-testid="ai-summarize">
          {summary ? 'Summarize again' : 'Summarize'}
        </Button>
        {canTriage && (
          <Button size="sm" icon={<UserCheck className="size-3.5" aria-hidden />} onClick={() => triage.mutate()} loading={triage.isPending} data-testid="ai-triage">
            Suggest triage
          </Button>
        )}
      </div>

      {briefFailed && <AINotice testId="ai-unavailable">{summary?.message ?? AI_FALLBACK_MESSAGE}</AINotice>}
      {summary?.available && (
        <div className="flex flex-col gap-2 rounded-lg border border-line bg-surface-2 p-3" data-testid="ai-summary">
          <p className="text-[13px] leading-relaxed">{summary.summary}</p>
          {summary.key_facts.length > 0 && (
            <ul className="flex flex-wrap gap-1" aria-label="Key facts" data-testid="ai-key-facts">
              {summary.key_facts.map((f) => (
                <li key={f} className="rounded bg-sunken px-1.5 py-0.5 font-mono text-[11.5px] text-ink-2">
                  {f}
                </li>
              ))}
            </ul>
          )}
          {brief.data && (
            <div className="flex flex-col gap-1 border-t border-line pt-2">
              <h3 className="text-[12px] font-medium text-ink-2">Similar bugs</h3>
              <DuplicateList items={brief.data.similar.duplicates} threshold={brief.data.similar.duplicate_threshold} />
            </div>
          )}
        </div>
      )}

      {(triage.isError || (rec && !rec.available)) && <AINotice testId="ai-triage-unavailable">{rec?.message ?? AI_FALLBACK_MESSAGE}</AINotice>}
      {rec?.available && (
        <div className="flex flex-col gap-3 rounded-lg border border-line bg-surface-2 p-3" data-testid="ai-triage-result">
          {rec.priority && can('bug:set_priority') && (
            <div className="flex flex-col gap-1" data-testid="ai-priority" data-value={rec.priority.value}>
              <div className="flex items-center justify-between gap-2 text-[12.5px]">
                <span>
                  Priority: <strong>{LEVEL_LABEL[rec.priority.value]}</strong>
                  {rec.priority.value === bug.priority && <span className="text-ink-3"> (current)</span>}
                </span>
                {rec.priority.value !== bug.priority && (
                  <Button size="sm" variant="ghost" className="h-6 px-2 text-accent" onClick={() => setPriority.mutate(rec.priority!.value)} loading={setPriority.isPending} data-testid="ai-apply-priority">
                    Apply
                  </Button>
                )}
              </div>
              <ConfidenceMeter value={rec.priority.confidence} low={rec.priority.low_confidence} />
              <p className="text-[12px] text-ink-2">{rec.priority.explanation}</p>
            </div>
          )}
          {can('bug:assign') && (
            <div className="flex flex-col gap-1.5">
              <h3 className="text-[12px] font-medium text-ink-2">Suggested developers</h3>
              {rec.developers.length === 0 ? (
                <p className="text-[12.5px] text-ink-3">No active developers to suggest.</p>
              ) : (
                <ol className="flex flex-col gap-2" data-testid="ai-developers">
                  {rec.developers.slice(0, 3).map((d, i) => (
                    <li key={d.developer_id} className="flex flex-col gap-0.5" data-testid="ai-developer" data-id={d.developer_id}>
                      <div className="flex items-center justify-between gap-2 text-[12.5px]">
                        <span>
                          <span className="text-ink-3 tabular-nums">{i + 1}.</span> <strong className="font-medium">{d.full_name}</strong>{' '}
                          <span className="text-ink-3 tabular-nums">{percent(d.score)} match</span>
                        </span>
                        {bug.assignee?.id === d.developer_id ? (
                          <span className="text-[12px] text-ink-3">Assigned</span>
                        ) : (
                          <Button size="sm" variant="ghost" className="h-6 px-2 text-accent" onClick={() => assign.mutate(d.developer_id)} loading={assign.isPending && assign.variables === d.developer_id} data-testid="ai-assign">
                            Assign
                          </Button>
                        )}
                      </div>
                      <p className="text-[12px] text-ink-2">{d.reasons.join('; ')}</p>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          )}
          <p className="text-[11.5px] text-ink-3">Suggestions only. Applying one records whether you followed it, so the AI can be evaluated.</p>
        </div>
      )}
    </section>
  )
}
