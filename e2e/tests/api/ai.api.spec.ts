/**
 * v2.0 AI endpoints, black-box against the running server. Every response is validated against the published
 * OpenAPI schema by ContractClient; these tests add the behavioural rules from the requirements:
 * suggestions only, confidence + explanation on every suggestion, decisions logged, keys never exposed.
 */
import { expect, test } from '@playwright/test'
import { ContractClient } from '../../fixtures/contract'
import { USERS, uniqueTitle } from '../../data/users'

let tester: ContractClient
let pm: ContractClient
let dev: ContractClient

test.beforeAll(async () => {
  ;[tester, pm, dev] = await Promise.all([ContractClient.as(USERS.tester), ContractClient.as(USERS.pm), ContractClient.as(USERS.dev)])
})
test.afterAll(async () => Promise.all([tester, pm, dev].map((c) => c.dispose())))

const draft = (extra: Record<string, string> = {}) => ({
  title: uniqueTitle('SQL error when saving profile'),
  description: 'Saving the profile fails with IntegrityError: duplicate key value on the users table in production.',
  ...extra,
})

interface Suggestion {
  value: string
  confidence: number
  explanation: string
  low_confidence: boolean
}
interface Analysis {
  analysis_id: number
  available: boolean
  status: string
  category: Suggestion | null
  severity: Suggestion | null
  priority: Suggestion | null
  summary: string | null
  key_facts: string[]
  duplicates: { bug_id: number; key: string; similarity: number }[]
  likely_duplicate: boolean
  duplicate_threshold: number
  developers: { developer_id: number; score: number; reasons: string[] }[]
}

const newBug = (title: string, description: string) => ({
  title,
  description,
  severity: 'MEDIUM',
  category: 'DATABASE',
  steps_to_reproduce: 'x',
  expected_result: 'y',
  actual_result: 'z',
})

test('status reports the provider and thresholds and never includes secrets', async () => {
  const res = await tester.call<Record<string, unknown>>('GET', '/ai/status', { expect: 200 })
  expect(res.body).toMatchObject({ provider: 'heuristic', available: true })
  expect(Object.keys(res.body).sort()).toEqual(['available', 'duplicate_threshold', 'min_confidence', 'model', 'provider', 'timeout_seconds'])
  expect(JSON.stringify(res.body)).not.toMatch(/api[_-]?key|secret|sk-[A-Za-z0-9]/i)
})

test('analyze: every suggestion carries a confidence in [0,1] and an explanation; nothing is persisted on the bug side', async () => {
  const before = (await tester.call<{ total: number }>('GET', '/bugs', { query: { page_size: 1 } })).body.total
  const { body } = await tester.call<Analysis>('POST', '/ai/analyze', { json: draft(), expect: 200 })
  expect(body.available).toBe(true)
  expect(body.category?.value).toBe('DATABASE')
  for (const s of [body.category, body.severity, body.priority]) {
    expect(s).not.toBeNull()
    expect(s!.confidence).toBeGreaterThanOrEqual(0)
    expect(s!.confidence).toBeLessThanOrEqual(1)
    expect(s!.explanation.length).toBeGreaterThan(5)
  }
  expect(body.key_facts.join(' ')).toContain('IntegrityError')
  expect((await tester.call<{ total: number }>('GET', '/bugs', { query: { page_size: 1 } })).body.total).toBe(before)
})

test('categorize returns only the category suggestion', async () => {
  const { body } = await tester.call<Analysis>('POST', '/ai/categorize', { json: draft(), expect: 200 })
  expect(body.category?.value).toBe('DATABASE')
  expect(body.duplicates).toEqual([])
})

test('validation: too-short drafts and ambiguous targets are 422 with field details', async () => {
  const short = await tester.call<{ error: { code: string } }>('POST', '/ai/analyze', { json: { title: 'ab', description: 'short' }, expect: 422 })
  expect(short.body.error.code).toBe('VALIDATION_ERROR')
  await tester.call('POST', '/ai/summarize', { json: { draft: draft(), bug_id: 1 }, expect: 422 })
  await tester.call('POST', '/ai/summarize', { json: {}, expect: 422 })
  await tester.call('POST', '/ai/summarize', { json: { bug_id: 99_999_999 }, expect: 404 })
})

test('duplicates: an existing bug with the same wording is the top match, above the threshold; the bug itself is excluded', async () => {
  const t = `zq${Date.now().toString(36)}`
  const title = `Quantum ${t} widget loses ${t} settings`
  const description = `After a restart the ${t} widget forgets all ${t} settings that were saved earlier.`
  const original = (await tester.call<{ id: number; key: string }>('POST', '/bugs', { json: newBug(title, description), expect: 201 })).body

  const { body } = await tester.call<Analysis>('POST', '/ai/duplicates', { json: { draft: { title, description } }, expect: 200 })
  expect(body.duplicates[0]).toMatchObject({ bug_id: original.id, key: original.key })
  expect(body.duplicates[0].similarity).toBeGreaterThanOrEqual(body.duplicate_threshold)
  expect(body.likely_duplicate).toBe(true)

  const self = await tester.call<Analysis>('POST', '/ai/duplicates', { json: { bug_id: original.id }, expect: 200 })
  expect(self.body.duplicates.map((d) => d.bug_id)).not.toContain(original.id)
})

test('summarize an existing bug returns a summary and key facts, but no classification', async () => {
  const bug = (
    await tester.call<{ id: number }>('POST', '/bugs', {
      json: newBug(uniqueTitle('Export 500'), 'Exporting returns HTTP 500 from POST /api/v1/exports. It started after version 2.3.1 was deployed. Users are blocked.'),
      expect: 201,
    })
  ).body
  const { body } = await dev.call<Analysis>('POST', '/ai/summarize', { json: { bug_id: bug.id }, expect: 200 })
  expect(body.summary).toBeTruthy()
  expect(body.key_facts).toEqual(expect.arrayContaining(['HTTP 500', 'POST /api/v1/exports']))
  expect([body.category, body.severity, body.priority]).toEqual([null, null, null])
})

test('recommendations rank active developers with a score and reasons', async () => {
  const { body } = await pm.call<Analysis>('POST', '/ai/recommendations', { json: { draft: draft() }, expect: 200 })
  expect(body.developers.length).toBeGreaterThan(0)
  const scores = body.developers.map((d) => d.score)
  expect(scores).toEqual([...scores].sort((a, b) => b - a))
  for (const d of body.developers) expect(d.reasons.length).toBeGreaterThan(0)
  expect(body.priority).not.toBeNull()
})

test('creating a bug with ai_analysis_id logs accepted and overridden fields; reuse and foreign analyses are refused', async () => {
  const d = draft()
  const analysis = (await pm.call<Analysis>('POST', '/ai/analyze', { json: d, expect: 200 })).body
  const otherSeverity = analysis.severity!.value === 'LOW' ? 'HIGH' : 'LOW'
  const payload = {
    ...newBug(d.title, d.description),
    category: analysis.category!.value,
    severity: otherSeverity,
    priority: analysis.priority!.value,
    ai_analysis_id: analysis.analysis_id,
  }
  // Someone else's analysis cannot be attached (and no bug is created).
  await tester.call('POST', '/bugs', { json: { ...payload, priority: undefined }, expect: 403 })

  const bug = (await pm.call<{ id: number }>('POST', '/bugs', { json: payload, expect: 201 })).body
  const log = await pm.call<{ items: { id: number; decisions: { field: string; accepted: boolean }[] }[] }>('GET', '/ai/analyses', { query: { bug_id: bug.id }, expect: 200 })
  const decided = Object.fromEntries(log.body.items[0].decisions.map((x) => [x.field, x.accepted]))
  expect(decided).toEqual({ CATEGORY: true, SEVERITY: false, PRIORITY: true })

  await pm.call('POST', '/bugs', { json: { ...payload, title: uniqueTitle('Reuse') }, expect: 409 })
})

test('duplicate decision: recorded once, only by the requester, only for a bug that was suggested', async () => {
  const t = `zq${Date.now().toString(36)}d`
  const title = `Orbital ${t} scheduler skips ${t} jobs`
  const description = `The ${t} scheduler skips queued ${t} jobs after midnight.`
  const original = (await tester.call<{ id: number; key: string }>('POST', '/bugs', { json: newBug(title, description), expect: 201 })).body
  const analysis = (await tester.call<Analysis>('POST', '/ai/analyze', { json: { title, description }, expect: 200 })).body
  const path = { analysis_id: analysis.analysis_id }

  await pm.call('POST', '/ai/analyses/{analysis_id}/decisions', { path, json: { action: 'OPENED_EXISTING', duplicate_bug_id: original.id }, expect: 403 })
  // An analysis without a duplicate warning has nothing to decide.
  // Wording no other bug uses: other tests create bugs from draft(), which would make this one a likely duplicate.
  const plain = (await tester.call<Analysis>('POST', '/ai/analyze', { json: { title: `Tooltip ${t}x flickers`, description: `The ${t}x tooltip flickers on hover.` }, expect: 200 })).body
  expect(plain.likely_duplicate).toBe(false)
  await tester.call('POST', '/ai/analyses/{analysis_id}/decisions', { path: { analysis_id: plain.analysis_id }, json: { action: 'OPENED_EXISTING', duplicate_bug_id: original.id }, expect: 409 })
  const ok = await tester.call<{ field: string; accepted: boolean; suggested_value: string; final_value: string }>('POST', '/ai/analyses/{analysis_id}/decisions', {
    path,
    json: { action: 'OPENED_EXISTING', duplicate_bug_id: original.id },
    expect: 201,
  })
  expect(ok.body).toMatchObject({ field: 'DUPLICATE', suggested_value: original.key, final_value: 'OPENED_EXISTING', accepted: true })
  await tester.call('POST', '/ai/analyses/{analysis_id}/decisions', { path, json: { action: 'OPENED_EXISTING', duplicate_bug_id: original.id }, expect: 409 })
  await tester.call('POST', '/ai/analyses/{analysis_id}/decisions', { path: { analysis_id: 99_999_999 }, json: { action: 'OPENED_EXISTING', duplicate_bug_id: original.id }, expect: 404 })
})

test('analysis log and stats: own scope for testers, everyone for PMs', async () => {
  await tester.call('POST', '/ai/categorize', { json: draft(), expect: 200 })
  const own = await tester.call<{ items: { requested_by: string }[]; total: number }>('GET', '/ai/analyses', { query: { page_size: 100 }, expect: 200 })
  expect(new Set(own.body.items.map((i) => i.requested_by))).toEqual(new Set([USERS.tester.name]))
  const all = await pm.call<{ total: number }>('GET', '/ai/analyses', { query: { page_size: 1 }, expect: 200 })
  expect(all.body.total).toBeGreaterThanOrEqual(own.body.total)

  const stats = await pm.call<{ analyses: number; fields: { field: string; acceptance_rate: number | null }[] }>('GET', '/ai/stats', { expect: 200 })
  expect(stats.body.fields.map((f) => f.field)).toEqual(['CATEGORY', 'SEVERITY', 'PRIORITY', 'DUPLICATE', 'ASSIGNEE'])
  for (const f of stats.body.fields) if (f.acceptance_rate !== null) expect(f.acceptance_rate).toBeGreaterThanOrEqual(0)
})
