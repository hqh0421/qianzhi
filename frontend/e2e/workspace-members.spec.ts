import { expect, test, type Browser, type Page } from '@playwright/test'

const password = 'E2e-member-lifecycle-2026!'

function uniqueEmail(prefix: string) {
  return `e2e-${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.test`
}

async function register(browser: Browser, prefix: string) {
  const context = await browser.newContext()
  const page = await context.newPage()
  const email = uniqueEmail(prefix)
  await page.goto('/login')
  await expect(page.getByTestId('auth-submit')).toBeEnabled()
  await page.getByTestId('auth-toggle-register').click()
  await page.locator('input[name="name"]').fill(`E2E ${prefix}`)
  await page.locator('input[name="workspace"]').fill(`E2E ${prefix} workspace`)
  await page.locator('input[name="email"]').fill(email)
  await page.locator('input[name="password"]').fill(password)
  await page.getByTestId('auth-submit').click()
  await expect(page).not.toHaveURL(/\/login/)
  return { context, page, email }
}

async function createInvitation(owner: Page, email: string, role = 'member') {
  await owner.goto('/settings/workspace')
  await expect(owner.getByTestId('invitation-email')).toBeVisible()
  await owner.getByTestId('invitation-email').fill(email)
  await owner.getByTestId('invitation-role').selectOption(role)
  await owner.getByTestId('create-invitation').click()
  await expect(owner.getByTestId('invitation-url')).toBeVisible()
  const url = await owner.getByTestId('invitation-url').locator('code').textContent()
  if (!url) throw new Error('Invitation URL was not rendered')
  return url
}

async function acceptInvitation(member: Page, url: string) {
  await member.goto(url)
  await expect(member.getByTestId('accept-invitation')).toBeVisible()
  await member.getByTestId('accept-invitation').click()
  await expect(member).toHaveURL(/\/settings\/workspace/)
}

test.describe('workspace member lifecycle', () => {
  test('invitation resend invalidates the old link and revoke prevents acceptance', async ({ browser }) => {
    const owner = await register(browser, 'owner-resend')
    const member = await register(browser, 'member-resend')
    try {
      const firstUrl = await createInvitation(owner.page, member.email)
      const invitation = owner.page.getByTestId('invitation-row').filter({ hasText: member.email })
      await invitation.getByTestId('resend-invitation').click()
      await expect.poll(() => owner.page.getByTestId('invitation-url').locator('code').textContent())
        .not.toEqual(firstUrl)
      const secondUrl = await owner.page.getByTestId('invitation-url').locator('code').textContent()
      expect(secondUrl).toBeTruthy()
      expect(secondUrl).not.toEqual(firstUrl)

      await member.page.goto(firstUrl)
      await member.page.getByTestId('accept-invitation').click()
      await expect(member.page.locator('.authError')).toBeVisible()

      await invitation.getByTestId('revoke-invitation').click()
      await owner.page.getByTestId('workspace-confirm').click()
      await expect(owner.page.getByTestId('invitation-row').filter({ hasText: member.email })).toHaveCount(0)
    } finally {
      await owner.context.close()
      await member.context.close()
    }
  })

  test('accepted non-owner can leave the workspace', async ({ browser }) => {
    const owner = await register(browser, 'owner-leave')
    const member = await register(browser, 'member-leave')
    try {
      await acceptInvitation(member.page, await createInvitation(owner.page, member.email))
      await expect(member.page.locator('.leaveWorkspaceButton')).toBeVisible()
      await member.page.locator('.leaveWorkspaceButton').click()
      await member.page.getByTestId('workspace-confirm').click()
      await expect(member.page).not.toHaveURL(/\/settings\/workspace/)

      await owner.page.reload()
      await expect(owner.page.getByTestId('member-row').filter({ hasText: member.email })).toHaveCount(0)
    } finally {
      await owner.context.close()
      await member.context.close()
    }
  })

  test('admin cannot transfer ownership and owner can transfer it', async ({ browser }) => {
    const owner = await register(browser, 'owner-transfer')
    const admin = await register(browser, 'admin-boundary')
    const successor = await register(browser, 'successor')
    try {
      await acceptInvitation(admin.page, await createInvitation(owner.page, admin.email, 'admin'))
      await admin.page.goto('/settings/workspace')
      const ownerRowForAdmin = admin.page.getByTestId('member-row').filter({ hasText: owner.email })
      await expect(ownerRowForAdmin.getByTestId('member-role')).toBeDisabled()
      await expect(admin.page.getByTestId('transfer-owner')).toHaveCount(0)

      await acceptInvitation(successor.page, await createInvitation(owner.page, successor.email))
      await owner.page.goto('/settings/workspace')
      const successorRow = owner.page.getByTestId('member-row').filter({ hasText: successor.email })
      await successorRow.getByTestId('transfer-owner').click()
      await owner.page.getByTestId('workspace-confirm').click()
      await expect(owner.page.getByTestId('transfer-owner')).toHaveCount(0)
    } finally {
      await owner.context.close()
      await admin.context.close()
      await successor.context.close()
    }
  })
})
