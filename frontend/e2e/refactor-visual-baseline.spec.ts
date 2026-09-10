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

const baselineFiles = [{
  id: 'visual-folder-1',
  name: '项目资料',
  size: 0,
  mime_type: 'folder',
  folder_id: null,
  created_at: '2026-08-14T08:00:00Z',
  updated_at: '2026-08-15T08:00:00Z',
  metadata: {},
  created_by: 'Qianzhi Baseline',
  resource_scope: 'team',
}, {
  id: 'visual-file-1',
  name: 'notes.txt',
  size: 1536,
  mime_type: 'text/plain',
  folder_id: null,
  created_at: '2026-08-13T08:00:00Z',
  updated_at: '2026-08-16T08:00:00Z',
  metadata: { source: 'chat_attachment' },
  created_by: 'Qianzhi Baseline',
  resource_scope: 'personal',
}]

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
    if (path === '/api/v1/files/workspace/list') {
      return json(route, { files: baselineFiles, total: baselineFiles.length })
    }
    if (path === '/api/v1/files/workspace/visual-file-1/content') {
      return json(route, { content: 'baseline content' })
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

  test('workspace confirmation keeps dialog and overlay cancellation behavior', async ({ page }) => {
    let revokeRequests = 0
    await page.route(`**/api/v1/auth/workspaces/${baselineWorkspace.id}/invitations/**`, (route) => {
      if (route.request().method() === 'DELETE') revokeRequests += 1
      return json(route, {})
    })
    await page.route(`**/api/v1/auth/workspaces/${baselineWorkspace.id}/invitations`, (route) => {
      return json(route, {
        invitations: revokeRequests === 0 ? [{
          id: 'visual-invitation-1',
          email: 'pending@example.test',
          role: 'member',
          expiresAt: '2026-08-23T00:00:00Z',
        }] : [],
      })
    })
    await page.goto('/settings/workspace')

    await page.getByTestId('revoke-invitation').click()
    const dialog = page.getByRole('dialog', { name: '撤销邀请' })
    await expect(dialog).toBeVisible()
    await dialog.getByRole('heading', { name: '撤销邀请' }).click()
    await expect(dialog).toBeVisible()

    await page.locator('.workspaceModalOverlay').click({ position: { x: 5, y: 5 } })
    await expect(dialog).toBeHidden()

    await page.getByTestId('revoke-invitation').click()
    await dialog.getByRole('button', { name: '取消' }).click()
    await expect(dialog).toBeHidden()

    await page.getByTestId('revoke-invitation').click()
    await dialog.getByRole('button', { name: '确认撤销' }).click()
    await expect.poll(() => revokeRequests).toBe(1)
    await expect(dialog).toBeHidden()
    await expect(page.getByTestId('revoke-invitation')).toHaveCount(0)
  })

  test('workspace audit filters keep selection and clear behavior', async ({ page }) => {
    await page.route(`**/api/v1/auth/workspaces/${baselineWorkspace.id}/audit-logs?**`, (route) => json(route, { logs: [] }))
    await page.goto('/settings/workspace')
    await page.getByRole('button', { name: '安全与权限' }).click()

    const actionFilter = page.getByTestId('audit-action-filter')
    const resourceFilter = page.getByTestId('audit-resource-filter')
    await actionFilter.selectOption('workspace.member.removed')
    await resourceFilter.selectOption('workspace_member')
    await expect(actionFilter).toHaveValue('workspace.member.removed')
    await expect(resourceFilter).toHaveValue('workspace_member')

    await page.getByRole('button', { name: '清除筛选' }).click()
    await expect(actionFilter).toHaveValue('')
    await expect(resourceFilter).toHaveValue('')
  })

  test('files page remains visually stable', async ({ page }) => {
    await page.goto('/files')
    await expect(page.getByRole('heading', { name: '文件库' })).toBeVisible()
    await expect(page.getByText('notes.txt')).toBeVisible()
    await expect(page.locator('.filesCard').filter({ hasText: 'notes.txt' }).getByTitle('下载'))
      .toHaveAttribute('href', '/api/v1/files/workspace/visual-file-1/download')
    await expect(page).toHaveScreenshot('files-page.png', {
      animations: 'disabled',
      fullPage: true,
    })
  })

  test('files page keeps search, filters, sorting and folder navigation behavior', async ({ page }) => {
    const listUrls: string[] = []
    await page.route('**/api/v1/files/workspace/list?**', (route) => {
      listUrls.push(route.request().url())
      return json(route, { files: baselineFiles, total: baselineFiles.length })
    })
    await page.goto('/files')

    await page.getByPlaceholder('搜索文件...').fill('  notes  ')
    await expect.poll(() => listUrls.some(url => new URL(url).searchParams.get('search') === 'notes')).toBe(true)

    const filters = page.locator('.filesControls select')
    await filters.nth(0).selectOption('chat')
    await filters.nth(1).selectOption('personal')
    await expect(page.locator('.filesCard')).toHaveCount(1)
    await expect(page.getByText('notes.txt')).toBeVisible()

    await page.getByRole('button', { name: '降序' }).click()
    await expect(page.getByRole('button', { name: '升序' })).toBeVisible()

    await filters.nth(0).selectOption('all')
    await filters.nth(1).selectOption('all')
    const folderRow = page.locator('.filesCard.folder').filter({ hasText: '项目资料' })
    await folderRow.focus()
    await folderRow.press('Enter')
    await expect.poll(() => listUrls.some(url => new URL(url).searchParams.get('folder_id') === 'visual-folder-1')).toBe(true)
    await expect(page.locator('.filesBreadcrumbCurrent')).toContainText('项目资料')

    await page.getByRole('button', { name: '全部文件' }).click()
    await expect.poll(() => listUrls.at(-1) ? new URL(listUrls.at(-1)!).searchParams.has('folder_id') : true).toBe(false)
  })

  test('files page keeps create and upload request contracts', async ({ page }) => {
    const createRequests: Array<{ path: string; body: unknown }> = []
    let uploadRequests = 0
    let uploadBody = ''
    let uploadUrl = ''
    await page.route('**/api/v1/files/workspace/**', (route) => {
      const request = route.request()
      const url = new URL(request.url())
      if (url.pathname === '/api/v1/files/workspace/list') {
        return json(route, { files: baselineFiles, total: baselineFiles.length })
      }
      if (request.method() === 'POST' && url.pathname === '/api/v1/files/workspace/upload') {
        uploadRequests += 1
        uploadBody = request.postData() || ''
        uploadUrl = request.url()
        return json(route, {})
      }
      if (request.method() === 'POST' && ['/api/v1/files/workspace/create', '/api/v1/files/workspace/folder'].includes(url.pathname)) {
        createRequests.push({ path: url.pathname, body: request.postDataJSON() })
        return json(route, {})
      }
      return json(route, {})
    })
    await page.goto('/files')

    await page.getByRole('button', { name: '新建文件夹', exact: true }).click()
    let dialog = page.locator('.filesCreateModal')
    await expect(dialog.getByRole('heading', { name: '新建文件夹' })).toBeVisible()
    await dialog.getByLabel('名称').fill('设计资料')
    await dialog.getByRole('button', { name: '创建', exact: true }).click()
    await expect.poll(() => createRequests.length).toBe(1)
    expect(createRequests[0]).toEqual({
      path: '/api/v1/files/workspace/folder',
      body: { name: '设计资料', content: '', folder_id: null, resource_scope: 'team' },
    })

    await page.getByRole('button', { name: '新建文件', exact: true }).click()
    dialog = page.locator('.filesCreateModal')
    await expect(dialog.getByRole('heading', { name: '新建文件' })).toBeVisible()
    await dialog.getByLabel('名称').fill('draft.txt')
    await dialog.getByRole('radio').nth(1).check()
    await dialog.getByRole('button', { name: '创建', exact: true }).click()
    await expect.poll(() => createRequests.length).toBe(2)
    expect(createRequests[1]).toEqual({
      path: '/api/v1/files/workspace/create',
      body: { name: 'draft.txt', content: '', folder_id: null, resource_scope: 'personal' },
    })

    await page.locator('input[type="file"]').setInputFiles({
      name: 'upload.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('upload baseline'),
    })
    await expect.poll(() => uploadRequests).toBe(1)
    expect(uploadBody).toContain('upload.txt')
    await expect(page.locator('input[type="file"]')).toHaveValue('')

    const folderRow = page.locator('.filesCard.folder').filter({ hasText: '项目资料' })
    await folderRow.click()
    await expect(page.locator('.filesBreadcrumbCurrent')).toContainText('项目资料')

    await page.getByRole('button', { name: '新建文件', exact: true }).click()
    dialog = page.locator('.filesCreateModal')
    await dialog.getByLabel('名称').fill('folder-draft.txt')
    await dialog.getByRole('button', { name: '创建', exact: true }).click()
    await expect.poll(() => createRequests.length).toBe(3)
    expect(createRequests[2]).toEqual({
      path: '/api/v1/files/workspace/create',
      body: { name: 'folder-draft.txt', content: '', folder_id: 'visual-folder-1', resource_scope: 'team' },
    })

    await page.locator('input[type="file"]').setInputFiles({
      name: 'folder-upload.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('folder upload baseline'),
    })
    await expect.poll(() => uploadRequests).toBe(2)
    expect(uploadBody).toContain('folder-upload.txt')
    expect(new URL(uploadUrl).searchParams.get('folder_id')).toBe('visual-folder-1')
    await expect(page.locator('input[type="file"]')).toHaveValue('')
  })

  test('files page keeps editor and delete confirmation behavior', async ({ page }) => {
    let savedBody: unknown = null
    let deleteRequests = 0
    let visibleFiles = [...baselineFiles]
    await page.route('**/api/v1/files/workspace/**', (route) => {
      const request = route.request()
      const path = new URL(request.url()).pathname
      if (path === '/api/v1/files/workspace/list') {
        return json(route, { files: visibleFiles, total: visibleFiles.length })
      }
      if (path === '/api/v1/files/workspace/visual-file-1/content' && request.method() === 'GET') {
        return json(route, { content: 'baseline content' })
      }
      if (path === '/api/v1/files/workspace/visual-file-1/content' && request.method() === 'PUT') {
        savedBody = request.postDataJSON()
        return json(route, {})
      }
      if (path === '/api/v1/files/workspace/visual-file-1' && request.method() === 'DELETE') {
        deleteRequests += 1
        visibleFiles = visibleFiles.filter(item => item.id !== 'visual-file-1')
        return json(route, {})
      }
      return json(route, {})
    })
    await page.goto('/files')

    let fileRow = page.locator('.filesCard').filter({ hasText: 'notes.txt' })
    await fileRow.getByTitle('编辑').click()
    const editor = page.locator('.filesEditorModal')
    await expect(editor).toBeVisible()
    await editor.locator('textarea').fill('updated content')
    await editor.getByRole('button', { name: '保存' }).click()
    await expect.poll(() => savedBody).toEqual({ content: 'updated content' })
    await expect(editor).toBeHidden()

    fileRow = page.locator('.filesCard').filter({ hasText: 'notes.txt' })
    await fileRow.getByTitle('删除').click()
    const alertDialog = page.locator('.filesDeleteModal')
    await expect(alertDialog).toBeVisible()
    await expect(alertDialog.getByRole('heading', { name: '删除文件？' })).toBeVisible()
    await page.locator('.filesCreateOverlay').click({ position: { x: 5, y: 5 } })
    await expect(alertDialog).toBeHidden()

    await fileRow.getByTitle('删除').click()
    await alertDialog.getByRole('button', { name: '删除', exact: true }).click()
    await expect.poll(() => deleteRequests).toBe(1)
    await expect(alertDialog).toBeHidden()
    await expect(page.getByText('notes.txt')).toHaveCount(0)
  })

  test('sidebar conversation row keeps menu and rename cancellation behavior', async ({ page }) => {
    let listRequests = 0
    let pinnedPatch: unknown = null
    let deleteRequests = 0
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
      if (route.request().method() === 'DELETE') {
        deleteRequests += 1
        return json(route, {})
      }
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

    await page.getByRole('button', { name: '管理会话：基线对话' }).click()
    await page.getByRole('menuitem', { name: '删除' }).click()
    await expect(page.getByRole('alertdialog')).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('alertdialog')).toBeHidden()

    await page.getByRole('button', { name: '管理会话：基线对话' }).click()
    await page.getByRole('menuitem', { name: '删除' }).click()
    await page.getByRole('alertdialog').getByRole('button', { name: '确认删除', exact: true }).click()
    await expect.poll(() => deleteRequests).toBe(1)
    await expect(page.getByRole('button', { name: '基线对话', exact: true })).toBeHidden()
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

  test('workspace chat completes through the stable Native public stream contract', async ({ page }) => {
    const conversationId = 'native-default-browser-conversation'
    let streamRequest: Record<string, unknown> | null = null

    await page.route('**/api/v1/conversations/conversations', async (route) => {
      if (route.request().method() !== 'POST') return route.fallback()
      return json(route, {
        conversation: {
          id: conversationId,
          title: '验证 Native 默认主链',
          surface: 'workspace_agent',
          pinned: false,
          createdAt: '2026-09-10T00:00:00Z',
          updatedAt: '2026-09-10T00:00:00Z',
        },
      })
    })
    await page.route(`**/api/v1/conversations/conversations/${conversationId}/messages`, (route) => json(route, {
      messages: [
        {
          id: 'native-default-user-message',
          role: 'user',
          content: '请验证默认主链',
          createdAt: '2026-09-10T00:00:00Z',
        },
        {
          id: 'native-default-assistant-message',
          role: 'assistant',
          content: 'Native 默认主链已完成。',
          createdAt: '2026-09-10T00:00:01Z',
        },
      ],
    }))
    await page.route('**/api/v1/agents/chat/stream', async (route) => {
      streamRequest = route.request().postDataJSON() as Record<string, unknown>
      const frames = [
        { type: 'step:started', data: { stepId: 'model-1', label: '模型执行' } },
        { type: 'activity', data: { title: '模型执行', detail: 'Native runtime', kind: 'analysis' } },
        { type: 'chunk', data: { text: 'Native 默认主链已完成。' } },
        { type: 'step:completed', data: { stepId: 'model-1', status: 'completed' } },
        { type: 'done', data: { conversationId, status: 'succeeded' } },
      ]
      return route.fulfill({
        status: 200,
        contentType: 'text/event-stream; charset=utf-8',
        body: `${frames.map((frame) => `data: ${JSON.stringify(frame)}\n\n`).join('')}data: [DONE]\n\n`,
      })
    })

    await page.goto('/chat/new')
    await page.getByPlaceholder('你想完成什么工作？交给千智来处理').fill('请验证默认主链')
    await page.getByTitle('发送').click()

    await expect(page.getByText('Native 默认主链已完成。')).toBeVisible()
    await expect.poll(() => streamRequest).toMatchObject({
      surface: 'workspace_agent',
      prompt: '请验证默认主链',
      conversationId,
      approvalMode: 'risk_only',
    })
  })

  test('switching conversations closes the previous citation sidebar', async ({ page }) => {
    await page.route('**/api/v1/conversations/conversations?**', (route) => json(route, {
      conversations: [
        {
          id: 'visual-citation-conversation-1',
          title: '资料会话一',
          surface: 'workspace_agent',
          pinned: false,
          createdAt: '2026-08-15T00:00:00Z',
          updatedAt: '2026-08-15T00:00:00Z',
        },
        {
          id: 'visual-citation-conversation-2',
          title: '资料会话二',
          surface: 'workspace_agent',
          pinned: false,
          createdAt: '2026-08-15T00:01:00Z',
          updatedAt: '2026-08-15T00:01:00Z',
        },
      ],
    }))
    await page.route('**/api/v1/conversations/conversations/*/messages', (route) => {
      const firstConversation = route.request().url().includes('visual-citation-conversation-1')
      return json(route, {
        messages: firstConversation ? [
          {
            id: 'visual-citation-user-1',
            role: 'user',
            content: '请查资料',
            createdAt: '2026-08-15T00:00:00Z',
          },
          {
            id: 'visual-citation-assistant-1',
            role: 'assistant',
            content: '这是带参考资料的回答。',
            createdAt: '2026-08-15T00:00:01Z',
            metadata: {
              citations: [{ type: 'web', title: '资料来源', url: 'https://example.test/source' }],
            },
          },
        ] : [
          {
            id: 'visual-citation-user-2',
            role: 'user',
            content: '第一个定位问题',
            createdAt: '2026-08-15T00:01:00Z',
          },
          {
            id: 'visual-citation-assistant-2',
            role: 'assistant',
            content: '用于验证主滚动容器的长回答。'.repeat(180),
            createdAt: '2026-08-15T00:01:01Z',
          },
          {
            id: 'visual-citation-user-3',
            role: 'user',
            content: '第二个定位问题',
            createdAt: '2026-08-15T00:02:00Z',
          },
          {
            id: 'visual-citation-assistant-3',
            role: 'assistant',
            content: '第二段回答。',
            createdAt: '2026-08-15T00:02:01Z',
          },
        ],
      })
    })

    await page.goto('/')
    await page.getByRole('button', { name: '资料会话一', exact: true }).click()
    await page.getByRole('button', { name: '参考1条资料' }).click()
    await expect(page.getByRole('complementary', { name: '参考资料' })).toBeVisible()

    await page.getByRole('button', { name: '资料会话二', exact: true }).click()
    await expect(page.getByRole('complementary', { name: '参考资料' })).toHaveCount(0)

    const messageBox = await page.locator('.chatMessage').first().boundingBox()
    const inputAreaBox = await page.locator('.chatInputArea').boundingBox()
    const chatViewBox = await page.locator('.chatView').boundingBox()
    expect(messageBox).not.toBeNull()
    expect(inputAreaBox).not.toBeNull()
    expect(chatViewBox).not.toBeNull()
    expect(Math.abs((messageBox?.width || 0) - (inputAreaBox?.width || 0))).toBeLessThanOrEqual(1)
    expect(Math.abs((messageBox?.x || 0) - (inputAreaBox?.x || 0))).toBeLessThanOrEqual(1)
    expect((chatViewBox?.y || 0) + (chatViewBox?.height || 0) - ((inputAreaBox?.y || 0) + (inputAreaBox?.height || 0))).toBeLessThanOrEqual(24)
    await expect(page.locator('.chatAssistantJumpToComposer')).toHaveCount(0)
    await expect(page.locator('.chatMainColumn')).toHaveCSS('overflow-y', 'auto')
    await expect(page.locator('.chatMessages')).toHaveCSS('overflow', 'visible')
    await expect(page.locator('.chatInputArea')).toHaveCSS('position', 'sticky')

    const composerBottomY = (await page.locator('.chatInputArea').boundingBox())?.y || 0
    await page.locator('.chatMainColumn').evaluate((element) => element.scrollTo({ top: 0 }))
    await expect.poll(async () => (await page.locator('.chatMainColumn').evaluate((element) => element.scrollTop))).toBeLessThanOrEqual(1)
    const composerTopY = (await page.locator('.chatInputArea').boundingBox())?.y || 0
    expect(Math.abs(composerBottomY - composerTopY)).toBeLessThanOrEqual(1)

    await page.locator('.chatInputHistory').hover()
    await page.getByRole('button', { name: '第二个定位问题', exact: true }).click()
    await expect.poll(async () => {
      const target = await page.locator('#chat-message-visual-citation-user-3').boundingBox()
      const container = await page.locator('.chatMainColumn').boundingBox()
      const composer = await page.locator('.chatInputArea').boundingBox()
      if (!target || !container || !composer) return false
      return target.y >= container.y && target.y < composer.y
    }).toBe(true)

    await page.getByRole('button', { name: '审批 · 仅风险操作', exact: true }).click()
    const approvalMenu = page.locator('.agentApprovalDropdown')
    await expect(approvalMenu).toBeVisible()
    const menuBox = await approvalMenu.boundingBox()
    expect(menuBox).not.toBeNull()
    expect(menuBox?.y || 0).toBeGreaterThanOrEqual(0)
    expect((menuBox?.y || 0) + (menuBox?.height || 0)).toBeLessThanOrEqual(900)
  })

  test('sidebar workflow row keeps menu and rename cancellation behavior', async ({ page }) => {
    let listRequests = 0
    const mutations: Array<{ method: string; body: unknown }> = []
    let workflowName = '基线工作流'
    let pinned = false
    await page.route('**/api/v1/workflows', (route) => {
      listRequests += 1
      return json(route, { workflows: [{
        id: 'visual-workflow-1',
        name: workflowName,
        description: '',
        prompt: '',
        nodes: [],
        edges: [],
        pinned,
        pinnedAt: null,
        createdAt: '2026-08-15T00:00:00Z',
        updatedAt: '2026-08-15T00:00:00Z',
      }] })
    })
    await page.route('**/api/v1/workflows/visual-workflow-1', async (route) => {
      const method = route.request().method()
      const body = route.request().postDataJSON() ?? null
      mutations.push({ method, body })
      if (method === 'DELETE') return json(route, {})
      if ((body as { name?: string })?.name) workflowName = (body as { name: string }).name
      if (typeof (body as { pinned?: unknown })?.pinned === 'boolean') pinned = (body as { pinned: boolean }).pinned
      return json(route, {
        workflow: {
          id: 'visual-workflow-1',
          name: workflowName,
          description: '',
          prompt: '',
          nodes: [],
          edges: [],
          pinned,
          pinnedAt: pinned ? '2026-08-16T00:01:00Z' : null,
          createdAt: '2026-08-15T00:00:00Z',
          updatedAt: '2026-08-16T00:01:00Z',
        },
      })
    })
    await page.goto('/')
    await page.getByRole('button', { name: '管理工作流：基线工作流' }).click()
    await expect(page.getByRole('menuitem', { name: '重命名' })).toBeVisible()
    await page.getByRole('menuitem', { name: '重命名' }).click()
    const input = page.getByRole('textbox', { name: '工作流名称' })
    await expect(input).toHaveValue('基线工作流')
    await input.press('Escape')
    await expect(page.getByRole('button', { name: '基线工作流', exact: true })).toBeVisible()
    expect(mutations).toEqual([])

    await page.getByRole('button', { name: '管理工作流：基线工作流' }).click()
    await page.getByRole('menuitem', { name: '重命名' }).click()
    const renameInput = page.getByRole('textbox', { name: '工作流名称' })
    await renameInput.fill('重命名工作流')
    await renameInput.press('Enter')
    await expect.poll(() => mutations).toContainEqual({ method: 'PATCH', body: { name: '重命名工作流' } })
    await expect(page.getByRole('button', { name: '重命名工作流', exact: true })).toBeVisible()

    await page.getByRole('button', { name: '管理工作流：重命名工作流' }).click()
    await page.getByRole('menuitem', { name: '置顶' }).click()
    await expect.poll(() => mutations).toContainEqual({ method: 'PATCH', body: { pinned: true } })

    await page.getByRole('button', { name: '管理工作流：重命名工作流' }).click()
    await page.getByRole('menuitem', { name: '删除' }).click()
    const dialog = page.getByRole('alertdialog')
    await expect(dialog.getByRole('heading', { name: '删除任务' })).toBeVisible()
    await dialog.getByRole('button', { name: '确认删除', exact: true }).click()
    await expect.poll(() => mutations.filter((mutation) => mutation.method === 'DELETE').length).toBe(1)
    await expect(page.getByRole('button', { name: '空白工作流', exact: true })).toBeVisible()
    expect(listRequests).toBe(1)
  })

  test('workflow list keeps workflowId URL priority over saved selection', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('qianzhi_workflowId', 'saved-workflow'))
    await page.route('**/api/v1/workflows', (route) => json(route, {
      workflows: [
        { id: 'requested-workflow', name: 'URL 工作流', description: '', prompt: '', nodes: [], edges: [], createdAt: '2026-08-15T00:00:00Z', updatedAt: '2026-08-15T00:00:00Z' },
        { id: 'saved-workflow', name: '已保存工作流', description: '', prompt: '', nodes: [], edges: [], createdAt: '2026-08-15T00:00:00Z', updatedAt: '2026-08-15T00:00:00Z' },
      ],
    }))
    await page.goto('/?workflowId=requested-workflow')
    await expect.poll(() => page.evaluate(() => localStorage.getItem('qianzhi_workflowId'))).toBe('requested-workflow')
    await expect(page.getByRole('button', { name: 'URL 工作流', exact: true }).locator('..')).toHaveClass(/active/)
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
    const assistantTab = page.getByRole('button', { name: '助手', exact: true })
    const configTab = page.getByRole('button', { name: '配置', exact: true })
    await expect(assistantTab).toHaveClass(/active/)
    await configTab.click()
    await expect(configTab).toHaveClass(/active/)
    await assistantTab.click()
    await expect(assistantTab).toHaveClass(/active/)
  })

  test('workspace module controller keeps legacy module fallback', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('qianzhi_activeModule', 'agents'))
    await page.goto('/')
    await expect(page.locator('.chatModule')).toBeVisible()
    await expect.poll(() => page.evaluate(() => localStorage.getItem('qianzhi_activeModule'))).toBe('chat')
  })

  test('login submission lands on the new-chat route with the chat module active', async ({ context, page }) => {
    let loggedIn = false
    await context.clearCookies()
    await page.route('**/api/v1/auth/me', (route) => {
      if (loggedIn) return json(route, baselineUser)
      return route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ detail: 'unauthorized' }) })
    })
    await page.route('**/api/v1/auth/login', (route) => {
      loggedIn = true
      return route.fulfill({
        status: 200,
        contentType: 'application/json; charset=utf-8',
        headers: { 'Set-Cookie': 'qianzhi_access_token=login-route-session; Path=/; SameSite=Lax' },
        body: JSON.stringify({
          access_token: 'login-route-access',
          refresh_token: 'login-route-refresh',
          user: baselineUser,
          workspaces: [baselineWorkspace],
        }),
      })
    })
    await page.addInitScript(() => localStorage.setItem('qianzhi_activeModule', 'workflow'))
    await page.goto('/login?next=%2F')
    await expect(page.getByTestId('auth-submit')).toBeEnabled()
    await page.getByLabel('邮箱号').fill('baseline@example.test')
    await page.getByLabel('密码', { exact: true }).fill('baseline-password')
    await page.getByTestId('auth-submit').click()
    await expect(page).toHaveURL('/chat/new')
    await expect(page.locator('.chatModule')).toBeVisible()
    await expect.poll(() => page.evaluate(() => localStorage.getItem('qianzhi_activeModule'))).toBe('chat')
  })
})
