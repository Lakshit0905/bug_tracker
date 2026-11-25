/**
 * v2.0 AI-assisted triage, end to end through the browser against the real API (heuristic provider, pinned in
 * data/env.ts so results are deterministic). What these journeys prove:
 *   - suggestions are requested explicitly and never applied for the user;
 *   - every suggestion can be applied or overridden, and the outcome is logged as accepted/overridden;
 *   - a likely duplicate is surfaced before submission and the reporter chooses what happens;
 *   - when the AI is off, failing or slow, the v1.0 manual workflow is unaffected.
 */
import { Api } from '../../fixtures/api'
import { expect, signInAs, test } from '../../fixtures/test'
import { USERS, uniqueTitle, type Account } from '../../data/users'

interface LogItem {
  id: number
  kind: string
  bug_id: number | null
  decisions: { field: string; suggested_value: string; final_value: string; accepted: boolean }[]
}

/** A word that occurs in no other bug, so similarity results can't be disturbed by data from parallel tests. */
const token = () => `zq${Math.random().toString(36).slice(2, 8)}`

async function analysesFor(account: Account, bugId?: number) {
  const api = await Api.login(account)
  const page = await api.get<{ items: LogItem[] }>('ai/analyses', bugId ? { bug_id: bugId } : undefined)
  await api.dispose()
  return page.items
}

const steps = { steps: '1. Open the sign-in page\n2. Enter the new password', expected: 'Signed in', actual: '401 Unauthorized' }

test.describe('AI assist on the report form', () => {
  test('suggestions appear only on request; apply one, override another; both outcomes are logged', async ({ page, bugForm, bugDetail }) => {
    await signInAs(page, USERS.pm)
    const analyzeCalls: string[] = []
    page.on('request', (r) => r.url().endsWith('/api/v1/ai/analyze') && analyzeCalls.push(r.method()))

    await bugForm.goto()
    await expect(bugForm.assistant()).toHaveAttribute('data-state', 'idle')
    await expect(bugForm.runAI()).toBeDisabled() // nothing to analyse yet
    await bugForm.field('title').fill(uniqueTitle('Cannot log in after password reset'))
    await bugForm.field('description').fill('After resetting the password, logging in with the new password returns HTTP 401 on POST /api/v1/auth/login.')
    await bugForm.field('steps_to_reproduce').fill(steps.steps)
    await bugForm.field('expected_result').fill(steps.expected)
    await bugForm.field('actual_result').fill(steps.actual)
    expect(analyzeCalls, 'typing must not send anything to the AI').toEqual([])

    await bugForm.suggest()
    expect(analyzeCalls).toEqual(['POST'])
    await expect(bugForm.suggestion('category')).toHaveAttribute('data-value', 'AUTHENTICATION')
    await expect(bugForm.suggestion('category').getByTestId('ai-confidence')).toContainText('% confident')
    await expect(bugForm.suggestion('category')).not.toHaveText('') // explanation shown
    // Nothing was filled in for the user.
    await expect(bugForm.field('category')).toHaveValue('')
    await expect(bugForm.field('severity')).toHaveValue('')

    await bugForm.apply('category').click()
    await expect(bugForm.field('category')).toHaveValue('AUTHENTICATION')
    await expect(bugForm.suggestion('category')).toHaveAttribute('data-applied', 'true')

    const suggestedSeverity = (await bugForm.suggestion('severity').getAttribute('data-value'))!
    const override = suggestedSeverity === 'LOW' ? 'MEDIUM' : 'LOW'
    await bugForm.field('severity').selectOption(override)
    await expect(bugForm.suggestion('severity')).toHaveAttribute('data-applied', 'false')

    await bugForm.submit().click()
    await expect(bugDetail.root()).toBeVisible()
    const bugId = Number(page.url().split('/').pop())

    const [analysis] = (await analysesFor(USERS.pm, bugId)).filter((a) => a.kind === 'ANALYZE')
    const byField = Object.fromEntries(analysis.decisions.map((d) => [d.field, d]))
    expect(byField.CATEGORY).toMatchObject({ suggested_value: 'AUTHENTICATION', final_value: 'AUTHENTICATION', accepted: true })
    expect(byField.SEVERITY).toMatchObject({ suggested_value: suggestedSeverity, final_value: override, accepted: false })
  })

  test('“Apply all” fills every suggested field; editing the text marks suggestions out of date until refreshed', async ({ page, bugForm }) => {
    await signInAs(page, USERS.pm)
    await bugForm.goto()
    await bugForm.field('title').fill(uniqueTitle('Reports page is very slow'))
    await bugForm.field('description').fill('The reports page takes over 10 seconds to load and requests time out.')
    await bugForm.suggest()
    await bugForm.applyAll().click()
    for (const f of ['severity', 'category', 'priority'] as const) {
      await expect(bugForm.field(f)).toHaveValue((await bugForm.suggestion(f).getAttribute('data-value'))!)
    }
    await expect(bugForm.applyAll()).toHaveCount(0)

    await bugForm.field('description').fill('The reports page takes over 10 seconds to load. Exporting a CSV also fails.')
    await expect(page.getByTestId('ai-stale')).toBeVisible()
    await expect(bugForm.suggestion('category')).toHaveAttribute('data-stale', 'true')
    await bugForm.suggest()
    await expect(page.getByTestId('ai-stale')).toHaveCount(0)
    await expect(bugForm.suggestion('category')).toHaveAttribute('data-stale', 'false')
  })

  test('testers get severity and category suggestions but never a priority suggestion', async ({ page, bugForm }) => {
    await signInAs(page, USERS.tester)
    await bugForm.goto()
    await bugForm.field('title').fill(uniqueTitle('Checkout button misaligned'))
    await bugForm.field('description').fill('On the checkout page the button overlaps the layout on narrow screens.')
    await bugForm.suggest()
    await expect(bugForm.suggestion('category')).toBeVisible()
    await expect(bugForm.suggestion('severity')).toBeVisible()
    await expect(bugForm.suggestion('priority')).toHaveCount(0)
    await expect(bugForm.field('priority')).toHaveCount(0)
  })
})

test.describe('Duplicate warning', () => {
  async function arrangeOriginal() {
    const t = token()
    const api = await Api.login(USERS.tester2)
    const original = await api.createBug({
      title: `Ledger ${t} export crashes with ${t} error`,
      description: `Exporting the ${t} ledger crashes the exporter with a ${t} error every time.`,
      category: 'BACKEND',
    })
    await api.dispose()
    return { original, title: `Ledger ${t} export crashes`, description: `Exporting the ${t} ledger crashes with the ${t} error.` }
  }

  test('a likely duplicate is shown before submitting; opening it records that the reporter followed the suggestion', async ({ page, bugForm, bugDetail }) => {
    const { original, title, description } = await arrangeOriginal()
    await signInAs(page, USERS.tester)
    await bugForm.goto()
    await bugForm.fill({ title, description, severity: 'MEDIUM', category: 'BACKEND', ...steps })
    await bugForm.suggest()
    await expect(page.getByTestId('ai-likely-duplicate')).toContainText(original.key)
    const first = bugForm.duplicates().first()
    await expect(first).toHaveAttribute('data-key', original.key)
    expect(Number(await first.getAttribute('data-similarity'))).toBeGreaterThanOrEqual(0.45)

    const creates: string[] = []
    page.on('request', (r) => r.method() === 'POST' && r.url().endsWith('/api/v1/bugs') && creates.push(r.url()))
    await bugForm.submit().click()
    await expect(bugForm.duplicateDialog()).toBeVisible()
    await expect(bugForm.duplicateDialog()).toContainText(original.key)
    await bugForm.duplicateDialog().getByTestId('duplicate-open-existing').click()

    await expect(bugDetail.key()).toHaveText(original.key)
    expect(creates, 'no bug may be created when the reporter opens the existing one').toEqual([])
    // Other tests run as this tester in parallel, so find the analysis by its decision rather than by position.
    const mine = (await analysesFor(USERS.tester)).find((a) => a.decisions.some((d) => d.field === 'DUPLICATE' && d.suggested_value === original.key))
    expect(mine?.decisions).toEqual([expect.objectContaining({ field: 'DUPLICATE', final_value: 'OPENED_EXISTING', accepted: true })])
  })

  test('“Report anyway” creates the bug and records that the duplicate suggestion was overridden', async ({ page, bugForm, bugDetail }) => {
    const { original, title, description } = await arrangeOriginal()
    await signInAs(page, USERS.tester)
    await bugForm.goto()
    await bugForm.fill({ title, description, severity: 'MEDIUM', category: 'BACKEND', ...steps })
    await bugForm.suggest()
    await bugForm.submit().click()
    await bugForm.duplicateDialog().getByTestId('duplicate-create-anyway').click()
    await expect(bugDetail.title()).toHaveText(title)
    expect(await bugDetail.key().textContent()).not.toBe(original.key)

    const bugId = Number(page.url().split('/').pop())
    const [analysis] = await analysesFor(USERS.tester, bugId)
    const dup = analysis.decisions.find((d) => d.field === 'DUPLICATE')
    expect(dup).toMatchObject({ suggested_value: original.key, final_value: 'CREATED_NEW', accepted: false })
  })
})

test.describe('Fallback to the manual workflow', () => {
  const draft = { title: 'Fallback check: export button missing', description: 'The export button is missing from the toolbar.', severity: 'LOW', category: 'UI', ...steps }

  test('network failure: the reporter is told and can still submit manually', async ({ page, bugForm, bugDetail }) => {
    await page.route('**/api/v1/ai/analyze', (r) => r.abort('failed'))
    await signInAs(page, USERS.tester)
    await bugForm.goto()
    await bugForm.fill({ ...draft, title: uniqueTitle(draft.title) })
    await bugForm.suggest()
    await expect(page.getByTestId('ai-unavailable')).toContainText('Fill in the fields yourself')
    await expect(bugForm.suggestion('category')).toHaveCount(0)
    await bugForm.submit().click()
    await expect(bugDetail.root()).toBeVisible()
  })

  test('server-side timeout: the message from the API is shown and the chosen values are saved untouched', async ({ page, bugForm, bugDetail }) => {
    await page.route('**/api/v1/ai/analyze', (r) =>
      r.fulfill({
        json: {
          analysis_id: 1, kind: 'ANALYZE', provider: 'openai', model: 'm', status: 'TIMEOUT', available: false,
          message: 'The AI service took too long to answer. Fill in the fields yourself.', latency_ms: 15000,
          category: null, severity: null, priority: null, summary: null, key_facts: [], duplicates: [],
          likely_duplicate: false, duplicate_threshold: 0.45, developers: [], warnings: [],
        },
      }),
    )
    await signInAs(page, USERS.tester)
    await bugForm.goto()
    await bugForm.fill({ ...draft, title: uniqueTitle(draft.title) })
    await bugForm.suggest()
    await expect(page.getByTestId('ai-unavailable')).toContainText('took too long')
    const sent = page.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith('/api/v1/bugs'))
    await bugForm.submit().click()
    expect((await sent).postDataJSON()).not.toHaveProperty('ai_analysis_id') // nothing to link when no suggestions were shown
    await expect(bugDetail.root()).toBeVisible()
  })

  test('AI switched off for the workspace: no button, a short note, v1.0 form', async ({ page, bugForm, bugDetail, bugAI }) => {
    await page.route('**/api/v1/ai/status', (r) =>
      r.fulfill({ json: { provider: 'disabled', model: null, available: false, timeout_seconds: 15, duplicate_threshold: 0.45, min_confidence: 0.4 } }),
    )
    await signInAs(page, USERS.tester)
    await bugForm.goto()
    await expect(page.getByTestId('ai-off')).toBeVisible()
    await expect(bugForm.runAI()).toHaveCount(0)
    await bugForm.fill({ ...draft, title: uniqueTitle(draft.title) })
    await bugForm.submit().click()
    await expect(bugDetail.root()).toBeVisible()
    await expect(bugAI.root()).toHaveCount(0)
  })
})

test.describe('AI assist on an existing bug', () => {
  test('anyone can summarise; developers get no triage actions', async ({ page, bugDetail, bugAI }) => {
    const api = await Api.login(USERS.tester)
    const bug = await api.createBug({
      title: uniqueTitle('Export fails'),
      description: 'Exporting a report returns HTTP 500 from POST /api/v1/exports on Chrome 126. Retrying does not help. Users lose their filters.',
      category: 'API',
    })
    await api.dispose()
    await signInAs(page, USERS.dev)
    await bugDetail.goto(bug.id)
    await expect(bugAI.triage()).toHaveCount(0)
    await bugAI.summarize().click()
    await expect(bugAI.summary()).toBeVisible()
    await expect(bugAI.keyFacts()).toContainText(['HTTP 500'])
    await expect(bugAI.keyFacts().filter({ hasText: '/api/v1/exports' })).toHaveCount(1)
  })

  test('PM assigns the top suggested developer; the bug updates and the decision is logged as followed', async ({ page, bugDetail, bugAI }) => {
    const api = await Api.login(USERS.tester)
    const bug = await api.createBug({ title: uniqueTitle('Slow query on dashboard'), description: 'The dashboard query is slow and times out under load.', category: 'PERFORMANCE', severity: 'HIGH' })
    await api.dispose()
    await signInAs(page, USERS.pm)
    await bugDetail.goto(bug.id)
    await bugAI.triage().click()
    await expect(bugAI.developers().first()).toBeVisible()
    const topId = await bugAI.developers().first().getAttribute('data-id')
    await bugAI.developers().first().getByTestId('ai-assign').click()
    await expect(bugDetail.assignee()).toHaveValue(topId!)
    await expect(bugAI.developers().first()).toContainText('Assigned')

    const recommend = (await analysesFor(USERS.pm, bug.id)).find((a) => a.kind === 'RECOMMEND')!
    expect(recommend.decisions).toEqual([expect.objectContaining({ field: 'ASSIGNEE', suggested_value: topId, final_value: topId, accepted: true })])
  })
})

test.describe('AI triage page', () => {
  test('a tester sees only their own analyses; the PM sees everyone’s with names; developers have no access', async ({ page, bugForm, aiPage, asUser }) => {
    await signInAs(page, USERS.tester2)
    await bugForm.goto()
    await bugForm.field('title').fill(uniqueTitle('Avatar upload fails'))
    await bugForm.field('description').fill('Uploading an avatar image fails with an error message.')
    await bugForm.suggest()
    await aiPage.goto()
    await expect(aiPage.provider()).toHaveAttribute('data-provider', 'heuristic')
    await expect(aiPage.rows().first()).toHaveAttribute('data-kind', 'ANALYZE')
    await expect(aiPage.rows().first()).not.toContainText(USERS.tester2.name) // own log: no requester column
    await expect(aiPage.fieldStats('CATEGORY')).toBeVisible()

    const pm = await asUser(USERS.pm)
    await pm.po.aiPage.goto()
    await expect(pm.getByText('Recent analyses', { exact: true })).toBeVisible()
    await expect(pm.po.aiPage.rows().filter({ hasText: USERS.tester2.name }).first()).toBeVisible()

    const dev = await asUser(USERS.dev)
    await expect(dev.getByTestId('nav-ai-triage')).toHaveCount(0)
    await dev.goto('/ai')
    await expect(dev.getByText('This page isn’t available for your role')).toBeVisible()
  })
})
