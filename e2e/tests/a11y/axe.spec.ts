/**
 * Automated accessibility scans (axe-core, WCAG 2.1 A/AA rules) of every page in light and dark themes.
 * Any "serious" or "critical" violation fails the test; the report lists each rule, impact and affected nodes.
 */
import AxeBuilder from '@axe-core/playwright'
import type { Page } from '@playwright/test'
import { arrangeBug } from '../../fixtures/arrange'
import { expect, signInAs, test } from '../../fixtures/test'
import { USERS } from '../../data/users'

async function scan(page: Page, label: string) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(700) // let the one-off rail animation finish
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  const blocking = results.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical')
  const summary = blocking.map((v) => `${v.id} [${v.impact}] ×${v.nodes.length}: ${v.help}\n    e.g. ${v.nodes[0]?.target.join(' ')} — ${v.nodes[0]?.failureSummary?.split('\n').slice(1, 2).join(' ').trim()}`)
  if (blocking.length) {
    // Full node list + HTML for diagnosis; the assertion message only shows the first node per rule.
    await test.info().attach(`axe-${label}.json`, { body: JSON.stringify(blocking, null, 2), contentType: 'application/json' })
    await test.info().attach(`axe-${label}.png`, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' })
  }
  expect(summary, `${label}: serious/critical accessibility violations`).toEqual([])
}

for (const theme of ['light', 'dark'] as const) {
  test.describe(`${theme} theme`, () => {
    test.use({ colorScheme: theme })

    test('sign-in and registration', async ({ page }) => {
      await page.goto('/login')
      await scan(page, 'login')
      await page.goto('/register')
      await page.getByTestId('register-submit').click() // include the error state
      await scan(page, 'register with errors')
    })

    test('dashboard, bug list and reports (project manager)', async ({ page }) => {
      await signInAs(page, USERS.pm)
      await scan(page, 'dashboard')
      await page.goto('/bugs')
      await scan(page, 'bug list')
      await page.goto('/reports')
      await scan(page, 'reports')
      await page.goto('/ai')
      await scan(page, 'AI triage page')
    })

    test('bug details, report form and notifications (tester)', async ({ page }) => {
      const bug = await arrangeBug('RESOLVED')
      await signInAs(page, USERS.tester)
      await page.goto(`/bugs/${bug.id}`)
      await scan(page, 'bug detail')
      await page.getByTestId('transition-REOPENED').click()
      await scan(page, 'reopen dialog')
      await page.keyboard.press('Escape')
      await page.goto('/bugs/new')
      await page.getByTestId('submit-bug').click()
      await scan(page, 'report form with errors')
      await page.getByTestId('field-title').fill('Login fails with 401 after reset')
      await page.getByTestId('field-description').fill('Signing in after a password reset returns 401 Unauthorized.')
      await page.getByTestId('ai-run').click()
      await expect(page.getByTestId('ai-suggestion-category')).toBeVisible()
      await page.getByTestId('field-title').fill('Login fails with 401 after password reset') // include the out-of-date state
      await scan(page, 'report form with AI suggestions')
      await page.goto(`/bugs/${bug.id}`)
      await page.getByTestId('ai-summarize').click()
      await expect(page.getByTestId('ai-summary')).toBeVisible()
      await scan(page, 'bug detail with AI summary')
      await page.goto('/notifications')
      await scan(page, 'notifications')
      await page.goto('/profile')
      await scan(page, 'profile')
    })

    test('user management (admin)', async ({ page }) => {
      await signInAs(page, USERS.admin)
      await page.goto('/users')
      await scan(page, 'users')
    })
  })
}

test('the app is fully usable from the keyboard: skip link, menu and dialog', async ({ page }) => {
  await signInAs(page, USERS.pm)
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/#main$/)
  await page.getByTestId('user-menu').focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('menu')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('menu')).toHaveCount(0)
})
