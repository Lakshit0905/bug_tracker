import { RefreshCw, Sparkles } from 'lucide-react'
import type { AIAnalysis, AIStatusInfo } from '../../types/api'
import { Button } from '../ui/Button'
import { AINotice, DuplicateList } from './AIParts'

export type AssistantState =
  | { kind: 'idle' }
  | { kind: 'loading' }
  | { kind: 'ready'; analysis: AIAnalysis; fingerprint: string }
  | { kind: 'unavailable'; message: string }

const FALLBACK = 'AI suggestions aren’t available right now. Fill in the fields yourself — nothing else is affected.'

/**
 * The reporter asks for suggestions explicitly: nothing is sent while they type, nothing is applied for them,
 * and every field stays editable. If the AI is off, slow or failing, the form works exactly as in v1.0.
 */
export function ReportAssistant({
  status,
  state,
  stale,
  canRun,
  onRun,
}: {
  status: AIStatusInfo | undefined
  state: AssistantState
  stale: boolean
  canRun: boolean
  onRun: () => void
}) {
  if (status && !status.available) {
    return (
      <AINotice testId="ai-off">
        AI suggestions are switched off for this workspace. Fill in the fields yourself.
      </AINotice>
    )
  }

  const analysis = state.kind === 'ready' ? state.analysis : null
  const top = analysis?.duplicates[0]

  return (
    <section aria-labelledby="ai-assist-title" className="flex flex-col gap-2.5 rounded-lg border border-line bg-surface-2 p-3" data-testid="ai-assistant" data-state={state.kind} data-stale={stale}>
      <div className="flex items-center justify-between gap-2">
        <h2 id="ai-assist-title" className="flex items-center gap-1.5 text-[13px] font-semibold">
          <Sparkles className="size-3.5 text-accent" aria-hidden /> AI assist
        </h2>
        {analysis && (
          <span className="text-[11.5px] text-ink-3" title={`${analysis.provider}${analysis.model ? ` · ${analysis.model}` : ''}`}>
            {analysis.latency_ms} ms
          </span>
        )}
      </div>

      {state.kind === 'idle' && (
        <p className="text-[12.5px] text-ink-2">
          Get a suggested severity and category, and a list of similar bugs, based on what you’ve written. You decide what to keep.
        </p>
      )}

      {state.kind === 'unavailable' && <AINotice testId="ai-unavailable">{state.message || FALLBACK}</AINotice>}

      {analysis && stale && (
        <AINotice tone="warn" testId="ai-stale">
          You’ve edited the report since these suggestions. Refresh them to match.
        </AINotice>
      )}

      {analysis?.likely_duplicate && top && (
        <AINotice tone="warn" testId="ai-likely-duplicate">
          This may already be reported as <strong>{top.key}</strong>. Check it before submitting.
        </AINotice>
      )}

      {analysis && analysis.warnings.length > 0 && (
        <ul className="list-disc pl-4 text-[12px] text-ink-2" data-testid="ai-warnings">
          {analysis.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}

      {analysis && (
        <div className="flex flex-col gap-1">
          <h3 className="text-[12px] font-medium text-ink-2">Similar bugs</h3>
          <DuplicateList items={analysis.duplicates} threshold={analysis.duplicate_threshold} newTab />
        </div>
      )}

      <Button
        size="sm"
        variant={analysis && !stale ? 'ghost' : 'secondary'}
        className="self-start"
        icon={analysis ? <RefreshCw className="size-3.5" aria-hidden /> : <Sparkles className="size-3.5" aria-hidden />}
        onClick={onRun}
        loading={state.kind === 'loading'}
        disabled={!canRun}
        data-testid="ai-run"
      >
        {analysis ? 'Refresh suggestions' : 'Suggest from report'}
      </Button>
      {!canRun && state.kind !== 'loading' && <p className="-mt-1 text-[11.5px] text-ink-3">Add a title and a short description first.</p>}
    </section>
  )
}

export { FALLBACK as AI_FALLBACK_MESSAGE }
