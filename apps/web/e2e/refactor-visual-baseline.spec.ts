import { expect, test, type Page, type Route } from '@playwright/test'

const baselineUser = {
  id: 'visual-user-1',
  name: 'Qianzhi Baseline',
  email: 'baseline@example.test',
}

const baselineWorkspace = {
  id: 'visual-workspace-1',
  name: '智能工作台',
  role: 'owner',
}

function json(route: Route, body: unknown) {
  return route.fulfill({
    status: 200,
    contentType: 'application/json; charset=utf-8',
    body: JSON.stringify(body),
  })
}

async function installBaselineApi(page: Page) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname

    if (path === '/api/v1/auth/me') return json(route, baselineUser)
    if (path === '/api/v1/auth/workspaces') return json(route, [baselineWorkspace])
    if (path === `/api/v1/auth/workspaces/${baselineWorkspace.id}/members`) {
      return json(route, {
        members: [{
          id: baselineUser.id,
          membershipId: 'visual-membership-1',
          name: baselineUser.name,
          email: baselineUser.email,
          role: 'owner',
        }],
      })
    }
    if (path === `/api/v1/auth/workspaces/${baselineWorkspace.id}/capabilities`) {
      return json(route, {
        role: 'owner',
        capabilities: {
          'workspace.member.manage': true,
          'workspace.owner.transfer': true,
          'audit.read': true,
        },
      })
    }
    if (path === `/api/v1/auth/workspaces/${baselineWorkspace.id}/invitations`) {
      return json(route, { invitations: [] })
    }
    if (path === '/api/v1/workflows') return json(route, { workflows: [] })
    if (path === '/api/v1/workflows/node-schemas') return json(route, { nodes: [] })
    if (path === '/api/v1/conversations/conversations') return json(route, { conversations: [] })

    return json(route, {})
  })
}

test.describe('FR-000 visual baseline', () => {
  test.use({ viewport: { width: 1440, height: 900 } })

  test.beforeEach(async ({ context, page }) => {
    await context.addCookies([{
      name: 'qianzhi_access_token',
      value: 'visual-baseline-session',
      domain: 'localhost',
      path: '/',
    }])
    await installBaselineApi(page)
  })

  test('workspace shell remains visually stable', async ({ page }) => {
    await page.goto('/')
    await expect(page.locator('.simShell')).toBeVisible()
    await expect(page).toHaveScreenshot('workspace-shell.png', {
      animations: 'disabled',
      fullPage: true,
    })
  })

  test('workspace settings remains visually stable', async ({ page }) => {
    await page.goto('/settings/workspace')
    await expect(page.getByRole('heading', { name: '工作区与成员' })).toBeVisible()
    await expect(page.getByText(baselineUser.email)).toBeVisible()
    await expect(page).toHaveScreenshot('workspace-settings.png', {
      animations: 'disabled',
      fullPage: true,
    })
  })

  test('workspace switcher popover remains visually stable', async ({ page }) => {
    await page.goto('/settings/workspace')
    await page.getByRole('button', { name: /智能工作台 · 所有者/ }).click()
    await expect(page.getByRole('option', { name: '智能工作台 · 所有者' })).toBeVisible()
    await expect(page).toHaveScreenshot('workspace-settings-switcher.png', {
      animations: 'disabled',
      fullPage: true,
    })
  })

  test('sidebar conversation row keeps menu and rename cancellation behavior', async ({ page }) => {
    let listRequests = 0
    let pinnedPatch: unknown = null
    await page.route('**/api/v1/conversations/conversations?**', (route) => {
      listRequests += 1
      return json(route, { conversations: [{
        id: 'visual-conversation-1',
        title: '基线对话',
        surface: 'workspace_agent',
        pinned: false,
        pinnedAt: null,
        createdAt: '2026-08-15T00:00:00Z',
        updatedAt: '2026-08-15T00:00:00Z',
      }] })
    })
    await page.route('**/api/v1/conversations/conversations/visual-conversation-1', async (route) => {
      pinnedPatch = route.request().postDataJSON()
      return json(route, {
        conversation: {
          id: 'visual-conversation-1',
          title: '基线对话',
          surface: 'workspace_agent',
          pinned: true,
          pinnedAt: '2026-08-15T00:01:00Z',
          createdAt: '2026-08-15T00:00:00Z',
          updatedAt: '2026-08-15T00:01:00Z',
        },
      })
    })
    await page.goto('/')
    await page.getByRole('button', { name: '管理会话：基线对话' }).click()
    await expect(page.getByRole('menuitem', { name: '重命名' })).toBeVisible()
    await page.getByRole('menuitem', { name: '重命名' }).click()
    const input = page.getByRole('textbox', { name: '会话名称' })
    await expect(input).toHaveValue('基线对话')
    await input.press('Escape')
    await expect(page.getByRole('button', { name: '基线对话', exact: true })).toBeVisible()
    await page.getByRole('button', { name: '管理会话：基线对话' }).click()
    await page.getByRole('menuitem', { name: '置顶' }).click()
    await expect.poll(() => pinnedPatch).toEqual({ pinned: true })
    expect(listRequests).toBe(1)
  })

  test('conversation selection keeps one message request and message mapping', async ({ page }) => {
    let messageRequests = 0
    await page.route('**/api/v1/conversations/conversations?**', (route) => json(route, {
      conversations: [{
        id: 'visual-conversation-select',
        title: '选择对话',
        surface: 'workspace_agent',
        pinned: false,
        createdAt: '2026-08-15T00:00:00Z',
        updatedAt: '2026-08-15T00:00:00Z',
      }],
    }))
    await page.route('**/api/v1/conversations/conversations/visual-conversation-select/messages', (route) => {
      messageRequests += 1
      return json(route, {
        messages: [{
          id: 'visual-message-1',
          role: 'user',
          content: '历史消息',
          createdAt: '2026-08-15T00:00:00Z',
        }],
      })
    })
    await page.goto('/')
    await page.getByRole('button', { name: '选择对话', exact: true }).click()
    await expect.poll(() => messageRequests).toBe(1)
  })

  test('sidebar workflow row keeps menu and rename cancellation behavior', async ({ page }) => {
    await page.route('**/api/v1/workflows', (route) => json(route, {
      workflows: [{
        id: 'visual-workflow-1',
        name: '基线工作流',
        description: '',
        prompt: '',
        nodes: [],
        edges: [],
        pinned: false,
        pinnedAt: null,
        createdAt: '2026-08-15T00:00:00Z',
        updatedAt: '2026-08-15T00:00:00Z',
      }],
    }))
    await page.goto('/')
    await page.getByRole('button', { name: '管理工作流：基线工作流' }).click()
    await expect(page.getByRole('menuitem', { name: '重命名' })).toBeVisible()
    await page.getByRole('menuitem', { name: '重命名' }).click()
    const input = page.getByRole('textbox', { name: '工作流名称' })
    await expect(input).toHaveValue('基线工作流')
    await input.press('Escape')
    await expect(page.getByRole('button', { name: '基线工作流', exact: true })).toBeVisible()
  })

  test('sidebar collapse state keeps hydration restore and persistence behavior', async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.setItem('qianzhi_sidebar_conversations_collapsed', 'true')
      localStorage.setItem('qianzhi_sidebar_workflows_collapsed', 'true')
    })
    await page.goto('/')
    const conversations = page.getByRole('button', { name: '对话记录', exact: true })
    const workflows = page.getByRole('button', { name: '工作流列表', exact: true })
    await expect(conversations).toHaveAttribute('aria-expanded', 'false')
    await expect(workflows).toHaveAttribute('aria-expanded', 'false')
    await conversations.click()
    await workflows.click()
    await expect.poll(() => page.evaluate(() => ({
      conversations: localStorage.getItem('qianzhi_sidebar_conversations_collapsed'),
      workflows: localStorage.getItem('qianzhi_sidebar_workflows_collapsed'),
    }))).toEqual({ conversations: 'false', workflows: 'false' })
  })

  test('workspace module controller keeps URL workflow priority', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('qianzhi_activeModule', 'logs'))
    await page.goto('/?module=workflow')
    await expect(page.locator('.workflowStudio')).toBeVisible()
    await expect.poll(() => page.evaluate(() => localStorage.getItem('qianzhi_activeModule'))).toBe('workflow')
  })

  test('workspace module controller keeps legacy module fallback', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('qianzhi_activeModule', 'agents'))
    await page.goto('/')
    await expect(page.locator('.chatModule')).toBeVisible()
    await expect.poll(() => page.evaluate(() => localStorage.getItem('qianzhi_activeModule'))).toBe('chat')
  })
})
