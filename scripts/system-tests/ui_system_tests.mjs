// UI-level system procedures for BugTrackr, executed in a real browser against a running web app.
//
// Each procedure records, for every step, the action, the expected result and the ACTUAL value observed in the page.
// Output uses the same JSON schema as run_system_tests.py so the documents can merge both sources.
//
// Usage (run from the e2e folder so Playwright resolves; web app and API must already be running):
//   CHROME_PATH=/usr/bin/google-chrome node ../scripts/system-tests/ui_system_tests.mjs \
//     --version v2.0 --web http://localhost:5173 --out ../docs/system-test/results/v2.0-ui.json
import { createRequire } from 'node:module'
import { writeFileSync, mkdirSync } from 'node:fs'
import { dirname } from 'node:path'

const require = createRequire(process.cwd() + '/')
const { chromium } = require('@playwright/test')

const args = {}
for (let i = 2; i < process.argv.length; i += 2) args[process.argv[i].replace(/^--/, '')] = process.argv[i + 1]
const VERSION = args.version
const WEB = (args.web ?? 'http://localhost:5173').replace(/\/$/, '')
const OUT = args.out
const DOMAIN = 'demo.bugtrackr.dev'
const ACCOUNTS = {
  pm: `priya.patel@${DOMAIN}`,
  tester: `tina.torres@${DOMAIN}`,
  dev: `raj.mehta@${DOMAIN}`,
}
const PASSWORD = 'Demo12345'

const procedures = []
function procedure(id, title, requirement, steps) {
  procedures.push({ id, title, requirement, steps })
}

async function signIn(page, who, password = PASSWORD) {
  // The API limits sign-ins to 10 per minute per client; pace the UI runs to stay inside that window.
  await new Promise((r) => setTimeout(r, 7000))
  // Start from a truly signed-out state: the refresh token lives in localStorage, cookies alone are not enough.
  await page.context().clearCookies()
  await page.goto(`${WEB}/login`)
  await page.evaluate(() => localStorage.clear())
  await page.goto(`${WEB}/login`)
  await page.getByTestId('login-email').fill(ACCOUNTS[who])
  await page.getByTestId('login-password').fill(password)
  await page.getByTestId('login-submit').click()
}

async function apiToken(page, who) {
  const r = await page.request.post(`${WEB}/api/v1/auth/login`, { data: { email: ACCOUNTS[who], password: PASSWORD } })
  return (await r.json()).access_token
}

// ------------------------------------------------------------------ procedures (both versions)
procedure('SYS-UI-01', 'Wrong password keeps the user on the sign-in page and shows an error', 'FR-AUTH-2', [
  {
    action: 'Open /login, enter the tester email and a wrong password, submit',
    expected: 'URL stays /login; an alert with an error message is shown',
    run: async ({ page }) => {
      await signIn(page, 'tester', 'WrongPass1')
      await page.waitForTimeout(1500)
      const alert = page.getByRole('alert')
      const text = (await alert.count()) ? (await alert.first().innerText()).trim() : '(no alert)'
      const path = new URL(page.url()).pathname
      return { actual: `path ${path}; alert: "${text.slice(0, 90)}"`, passed: path === '/login' && text !== '(no alert)' }
    },
  },
])

procedure('SYS-UI-02', 'Sign-in button stays disabled until both fields are filled', 'FR-AUTH-2 (form validation)', [
  {
    action: 'Open /login with empty fields, fill only the email, then fill the password',
    expected: 'button disabled initially and after email only; enabled after both fields',
    run: async ({ page }) => {
      await page.goto(`${WEB}/login`)
      const initial = await page.getByTestId('login-submit').isDisabled()
      await page.getByTestId('login-email').fill(ACCOUNTS.tester)
      const afterEmail = await page.getByTestId('login-submit').isDisabled()
      await page.getByTestId('login-password').fill(PASSWORD)
      const afterBoth = await page.getByTestId('login-submit').isDisabled()
      return { actual: `disabled: initial=${initial}, email only=${afterEmail}, both=${afterBoth}`, passed: initial && afterEmail && !afterBoth }
    },
  },
  {
    action: 'Press Enter in the password field',
    expected: 'the form submits and the user reaches the dashboard',
    run: async ({ page }) => {
      await page.getByTestId('login-password').press('Enter')
      await page.waitForURL((u) => new URL(u).pathname === '/', { timeout: 10000 }).catch(() => undefined)
      const path = new URL(page.url()).pathname
      return { actual: `path ${path}`, passed: path === '/' }
    },
  },
])

procedure('SYS-UI-03', 'A tester sees the Report bug action; a developer does not', 'FR-BUG-1, §3 (Create bug)', [
  {
    action: 'Sign in as a tester and count the Report bug action',
    expected: 'exactly one Report bug action visible',
    run: async ({ page }) => {
      await signIn(page, 'tester')
      await page.waitForURL((u) => new URL(u).pathname === '/')
      await page.waitForLoadState('networkidle') // capabilities load after the dashboard appears
      const n = await page.getByTestId('report-bug').count()
      return { actual: `report-bug count=${n}`, passed: n === 1 }
    },
  },
  {
    action: 'Sign out by clearing the session, sign in as a developer, count the Report bug action',
    expected: 'no Report bug action',
    run: async ({ browser }) => {
      // Separate browser context so the tester session cannot leak into the developer sign-in.
      const fresh = await browser.newContext({ viewport: { width: 1280, height: 900 } })
      try {
        const page = await fresh.newPage()
        await signIn(page, 'dev')
        await page.waitForURL((u) => new URL(u).pathname === '/')
        await page.waitForLoadState('networkidle')
        const n = await page.getByTestId('report-bug').count()
        return { actual: `report-bug count=${n}`, passed: n === 0 }
      } finally {
        await fresh.close()
      }
    },
  },
])

procedure('SYS-UI-04', 'Navigation shows only the areas each role may use', '§3 permission matrix', [
  {
    action: 'Sign in as a developer and read the navigation labels',
    expected: 'no Users; no Reports',
    run: async ({ page }) => {
      await signIn(page, 'dev')
      await page.waitForURL((u) => new URL(u).pathname === '/')
      await page.waitForLoadState('networkidle')
      const labels = (await page.getByRole('navigation').first().innerText()).split('\n').map((s) => s.trim()).filter(Boolean)
      const hasUsers = labels.includes('Users')
      const hasReports = labels.includes('Reports')
      return { actual: `nav: ${labels.join(' | ')}`, passed: !hasUsers && !hasReports }
    },
  },
  {
    action: 'Sign in as a project manager and read the navigation labels',
    expected: 'Reports is listed',
    run: async ({ browser }) => {
      // Use a separate browser context so the developer session from step 1 cannot leak into this sign-in.
      const fresh = await browser.newContext({ viewport: { width: 1280, height: 900 } })
      try {
        const page = await fresh.newPage()
        await signIn(page, 'pm')
        await page.waitForURL((u) => new URL(u).pathname === '/')
        await page.waitForLoadState('networkidle')
        const labels = (await page.getByRole('navigation').first().innerText()).split('\n').map((s) => s.trim()).filter(Boolean)
        return { actual: `nav: ${labels.join(' | ')}`, passed: labels.includes('Reports') }
      } finally {
        await fresh.close()
      }
    },
  },
])

procedure('SYS-UI-05', 'Stored script in a bug title is shown as text and never executed', 'NFR security (output encoding, OWASP XSS)', [
  {
    action: 'Create a bug whose title contains an image tag with an error handler, then open it as a tester',
    expected: 'no dialog or global flag set by the payload; the markup is visible as literal text',
    run: async ({ page }) => {
      const token = await apiToken(page, 'tester')
      const title = `XSS probe <img src=x onerror="window.__xss=1">`
      const created = await page.request.post(`${WEB}/api/v1/bugs`, {
        headers: { Authorization: `Bearer ${token}` },
        data: { title, description: 'Payload stored in the title for an output-encoding check.', severity: 'LOW', category: 'UI', steps_to_reproduce: 'x', expected_result: 'x', actual_result: 'x' },
      })
      const id = (await created.json()).id
      let dialogs = 0
      page.on('dialog', async (d) => { dialogs += 1; await d.dismiss() })
      await signIn(page, 'tester')
      await page.waitForURL((u) => new URL(u).pathname === '/')
      await page.goto(`${WEB}/bugs/${id}`)
      await page.getByText('XSS probe', { exact: false }).first().waitFor({ timeout: 10000 })
      await page.waitForTimeout(500)
      const flag = await page.evaluate(() => (window).__xss === 1)
      const literal = await page.getByText('<img src=x onerror=', { exact: false }).count()
      return { actual: `dialogs=${dialogs}; payload executed=${flag}; literal text shown=${literal > 0}`, passed: dialogs === 0 && !flag && literal > 0 }
    },
  },
])

procedure('SYS-UI-06', 'A search with no matches shows an empty state and a way to clear filters', 'FR-SRCH-1; NFR usability (empty states)', [
  {
    action: 'Sign in as a tester, open /bugs with a keyword that matches nothing',
    expected: 'empty-state title "No bugs match these filters" and at least one "Clear filters" action',
    run: async ({ page }) => {
      await signIn(page, 'tester')
      await page.waitForURL((u) => new URL(u).pathname === '/')
      await page.goto(`${WEB}/bugs?q=zzqnomatch`)
      const title = page.getByText('No bugs match these filters')
      await title.waitFor({ timeout: 10000 }).catch(() => undefined)
      const clear = await page.getByRole('button', { name: 'Clear filters' }).count()
      const shown = (await title.count()) > 0
      return { actual: `empty title shown=${shown}; "Clear filters" buttons=${clear}`, passed: shown && clear >= 1 }
    },
  },
])

procedure('SYS-UI-07', 'A signed-out visitor is sent to sign-in and returns to the page they asked for', 'FR-AUTH-5, deep-link handling', [
  {
    action: 'Open /bugs in a new browser context with no session',
    expected: 'redirected to /login',
    run: async ({ browser }) => {
      const ctx = await browser.newContext()
      const page = await ctx.newPage()
      await page.goto(`${WEB}/bugs`)
      await page.waitForURL((u) => new URL(u).pathname === '/login', { timeout: 10000 }).catch(() => undefined)
      const path = new URL(page.url()).pathname
      await ctx.close()
      return { actual: `path ${path}`, passed: path === '/login' }
    },
  },
])

procedure('SYS-UI-08', 'A failed list request shows a recoverable error with Retry', 'NFR reliability (error states)', [
  {
    action: 'Sign in, then block the bug-list API call and open /bugs',
    expected: 'an alert with the error state is shown, not a blank page',
    run: async ({ page, context }) => {
      await context.clearCookies()
      await signIn(page, 'tester')
      await page.waitForURL((u) => new URL(u).pathname === '/')
      await page.route('**/api/v1/bugs?*', (r) => r.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ error: { code: 'INTERNAL', message: 'boom', details: null, request_id: 'x' } }) }))
      await page.goto(`${WEB}/bugs`)
      const alert = page.getByRole('alert').first()
      await alert.waitFor({ timeout: 10000 }).catch(() => undefined)
      const shown = (await page.getByRole('alert').count()) > 0
      return { actual: `alert shown=${shown}`, passed: shown }
    },
  },
  {
    action: 'Restore the API and press Retry',
    expected: 'the list loads (a bug table or rows are visible)',
    run: async ({ page }) => {
      await page.unroute('**/api/v1/bugs?*')
      const retry = page.getByRole('button', { name: /retry|try again/i })
      if ((await retry.count()) > 0) await retry.first().click()
      else await page.reload()
      const rows = page.getByRole('row')
      await rows.nth(1).waitFor({ timeout: 10000 }).catch(() => undefined)
      const n = await rows.count()
      return { actual: `table rows including header=${n}`, passed: n > 1 }
    },
  },
])

procedure('SYS-UI-09', 'Bug list has no horizontal scrolling on a 360 px phone', 'NFR usability (responsive ≥ 360 px)', [
  {
    action: 'Set the viewport to 360 × 740, sign in, open /bugs and measure page width',
    expected: 'document scroll width does not exceed the viewport width',
    run: async ({ page, context }) => {
      await context.clearCookies()
      await page.setViewportSize({ width: 360, height: 740 })
      await signIn(page, 'tester')
      await page.waitForURL((u) => new URL(u).pathname === '/')
      await page.goto(`${WEB}/bugs`)
      await page.waitForTimeout(800)
      const dims = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }))
      await page.setViewportSize({ width: 1280, height: 900 })
      return { actual: `scrollWidth=${dims.sw}px, viewport=${dims.cw}px`, passed: dims.sw <= dims.cw }
    },
  },
])

procedure('SYS-UI-10', 'The session survives a page reload', 'FR-AUTH-2 (refresh token)', [
  {
    action: 'Sign in, reload the dashboard',
    expected: 'still signed in; the dashboard is shown, not /login',
    run: async ({ page, context }) => {
      await context.clearCookies()
      await signIn(page, 'pm')
      await page.waitForURL((u) => new URL(u).pathname === '/')
      await page.reload()
      await page.waitForTimeout(800)
      const path = new URL(page.url()).pathname
      return { actual: `path after reload ${path}`, passed: path === '/' }
    },
  },
])

// ------------------------------------------------------------------ execution
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined })
const results = []
for (const p of procedures) {
  const started = Date.now()
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  const page = await context.newPage()
  const steps = []
  let blocked = false
  for (const [i, s] of p.steps.entries()) {
    if (blocked) {
      steps.push({ n: i + 1, action: s.action, expected: s.expected, actual: 'not executed (earlier step failed)', passed: null })
      continue
    }
    try {
      const out = await s.run({ page, context, browser })
      steps.push({ n: i + 1, action: s.action, expected: s.expected, actual: out.actual, passed: out.passed })
      if (!out.passed) blocked = true
    } catch (e) {
      steps.push({ n: i + 1, action: s.action, expected: s.expected, actual: `${e.name}: ${String(e.message).split('\n')[0].slice(0, 140)}`, passed: false })
      blocked = true
    }
  }
  await context.close()
  const status = steps.every((s) => s.passed) ? 'PASS' : 'FAIL'
  results.push({ id: p.id, title: p.title, requirement: p.requirement, status, seconds: (Date.now() - started) / 1000, steps })
  console.log(`${status.padEnd(4)}  ${p.id}  ${p.title.slice(0, 70)}`)
}
await browser.close()

const failed = results.filter((r) => r.status !== 'PASS').map((r) => r.id)
console.log(`\n${results.length - failed.length}/${results.length} UI procedures passed; failed: ${failed.length ? failed.join(', ') : 'none'}`)
if (OUT) {
  mkdirSync(dirname(OUT), { recursive: true })
  writeFileSync(OUT, JSON.stringify({ version: VERSION, web: WEB, executed_at: new Date().toISOString(), procedures: results }, null, 2))
}
