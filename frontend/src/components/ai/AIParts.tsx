import clsx from 'clsx'
import { AlertTriangle, Check, ExternalLink, Sparkles } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { STATUS_LABEL, percent } from '../../lib/format'
import type { AIDuplicate, AISuggestion } from '../../types/api'
import { Button } from '../ui/Button'

/** Confidence is always shown as a number; the bar is a secondary cue, never the only one. */
export function ConfidenceMeter({ value, low }: { value: number; low?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5" data-testid="ai-confidence" data-value={value}>
      <span className="relative h-1.5 w-12 overflow-hidden rounded-full bg-sunken" aria-hidden>
        <span className={clsx('absolute inset-y-0 left-0 rounded-full', low ? 'bg-warn' : 'bg-accent')} style={{ width: `${Math.round(value * 100)}%` }} />
      </span>
      <span className="text-[12px] tabular-nums text-ink-2">{percent(value)} confident</span>
    </span>
  )
}

/** One suggestion shown under the field it would change. Applying only fills the field; the reporter still submits. */
export function SuggestionHint<V extends string>({
  field,
  suggestion,
  current,
  label,
  onApply,
  stale,
}: {
  field: string
  suggestion: AISuggestion<V>
  current: string
  label: (v: V) => string
  onApply: (v: V) => void
  stale?: boolean
}) {
  const applied = current === suggestion.value
  return (
    <div
      className={clsx('-mt-3 rounded-md border px-2.5 py-2 text-[12.5px]', stale ? 'border-dashed border-line-strong' : 'border-accent/30 bg-accent-soft/40')}
      data-testid={`ai-suggestion-${field}`}
      data-value={suggestion.value}
      data-applied={applied}
      data-stale={stale ?? false}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-1.5">
          <Sparkles className="size-3.5 shrink-0 text-accent" aria-hidden />
          <span className="truncate">
            Suggested: <strong className="font-semibold">{label(suggestion.value)}</strong>
            {stale && <span className="text-ink-3"> (out of date)</span>}
          </span>
        </span>
        {applied ? (
          <span className="inline-flex items-center gap-1 text-[12px] text-success">
            <Check className="size-3.5" aria-hidden /> Applied
          </span>
        ) : (
          <Button size="sm" variant="ghost" className="h-6 px-2 text-accent" onClick={() => onApply(suggestion.value)} data-testid={`ai-apply-${field}`}>
            Apply
          </Button>
        )}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
        <ConfidenceMeter value={suggestion.confidence} low={suggestion.low_confidence} />
        {suggestion.low_confidence && (
          <span className="rounded bg-warn-soft px-1.5 text-[11.5px] font-medium text-warn" data-testid="ai-low-confidence">
            Low confidence — check before applying
          </span>
        )}
      </div>
      <p className="mt-1 text-ink-2">{suggestion.explanation}</p>
      {suggestion.adjusted_by_rule && <p className="mt-1 text-ink-3">Adjusted by rule: {suggestion.adjusted_by_rule}</p>}
    </div>
  )
}

export function DuplicateList({ items, threshold, newTab }: { items: AIDuplicate[]; threshold: number; newTab?: boolean }) {
  if (items.length === 0) return <p className="text-[12.5px] text-ink-3">No similar bugs found.</p>
  return (
    <ul className="flex flex-col gap-1" data-testid="ai-duplicates">
      {items.map((d) => {
        const strong = d.similarity >= threshold
        return (
          <li key={d.bug_id} data-testid="ai-duplicate" data-key={d.key} data-similarity={d.similarity}>
            <Link
              to={`/bugs/${d.bug_id}`}
              {...(newTab ? { target: '_blank', rel: 'noopener' } : {})}
              className="group flex items-start gap-2 rounded-md px-1.5 py-1 hover:bg-sunken"
            >
              <span className={clsx('mt-px w-9 shrink-0 text-right text-[12px] font-semibold tabular-nums', strong ? 'text-warn' : 'text-ink-3')} title="Similarity">
                {percent(d.similarity)}
              </span>
              <span className="min-w-0 flex-1 text-[12.5px]">
                <span className="tabular-nums text-ink-3">{d.key}</span> <span className="text-ink group-hover:text-accent">{d.title}</span>
                <span className="block text-[11.5px] text-ink-3">{STATUS_LABEL[d.status]}</span>
              </span>
              {newTab && <ExternalLink className="mt-0.5 size-3 shrink-0 text-ink-3" aria-label="opens in a new tab" />}
            </Link>
          </li>
        )
      })}
    </ul>
  )
}

export function AINotice({ tone = 'info', children, testId }: { tone?: 'info' | 'warn'; children: ReactNode; testId?: string }) {
  return (
    <div
      role="status"
      data-testid={testId}
      className={clsx(
        'flex gap-2 rounded-md border px-2.5 py-2 text-[12.5px]',
        tone === 'warn' ? 'border-warn/30 bg-warn-soft text-warn' : 'border-line bg-sunken text-ink-2',
      )}
    >
      {tone === 'warn' ? <AlertTriangle className="mt-px size-3.5 shrink-0" aria-hidden /> : <Sparkles className="mt-px size-3.5 shrink-0" aria-hidden />}
      <div>{children}</div>
    </div>
  )
}

/** A stable fingerprint of the text the AI saw, so the UI can tell when suggestions are out of date. */
export function draftFingerprint(v: { title: string; description: string; steps_to_reproduce?: string; expected_result?: string; actual_result?: string; environment?: string }): string {
  return [v.title, v.description, v.steps_to_reproduce, v.expected_result, v.actual_result, v.environment].map((s) => (s ?? '').trim()).join('\u0000')
}
