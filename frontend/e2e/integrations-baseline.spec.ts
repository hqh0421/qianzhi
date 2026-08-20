import { expect, test, type Page, type Route } from '@playwright/test'

const workspace = { id: 'integration-workspace-1', name: '集成测试工作区', role: 'owner' }

const plugins = [{
  id: 'gmail', version: '1.0.0', name: 'Gmail', publisher: '千智官方', description: '搜索、读取并发送 Gmail 邮件。',
  category: '办公协作', source: 'official', iconKey: 'gmail', componentTypes: ['connector'], actionCount: 4,
  availability: 'available', riskLevel: 'write', detailUrl: '', tags: ['邮件'], installCount: 1280,
  requirements: ['Google Workspace 账号'], features: ['搜索邮件', '创建草稿'], setupSteps: ['安装插件', '配置应用'],
  deprecated: false, configurationAvailable: true, runtimeReady: true,
}, {
  id: 'notion', version: '1.0.0', name: 'Notion', publisher: '千智官方', description: '连接 Notion 工作区。',
  category: '知识管理', source: 'official', iconKey: 'notion', componentTypes: ['mcp'], actionCount: 3,
  availability: 'available', riskLevel: 'read', detailUrl: '', tags: ['知识库'], installCount: 860,
  requirements: [], features: ['搜索页面'], setupSteps: ['安装插件'], deprecated: false,
  configurationAvailable: true, runtimeReady: true,
}]

const installation = {
  id: 'installation-gmail', workspaceId: workspace.id, pluginId: 'gmail', version: '1.0.0', latestVersion: '1.0.0',
  updateAvailable: false, rollbackAvailable: false, rollbackTargetVersion: null, releaseSignatureStatus: 'verified',
  releaseManifestSha256: 'baseline', status: 'configuration_required', enabled: true, installedBy: 'user-1',
  createdAt: '2026-08-20T00:00:00Z', updatedAt: '2026-08-20T00:00:00Z',
}

type CapturedRequest = { method: string; path: string; body: unknown }

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({ status, contentType: 'application/json; charset=utf-8', body: JSON.stringify(body) })
}

async function installIntegrationApi(page: Page, requests: CapturedRequest[], installed = false) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname.replace('/api/v1', '')
    const method = request.method()
    const body = method === 'GET' ? undefined : request.postDataJSON()

    if (path === '/auth/me') return json(route, { id: 'integration-user-1', name: 'Integration Baseline', email: 'integration@example.test' })
    if (path === '/auth/workspaces') return json(route, [workspace])
    if (path === '/integrations/catalog') {
      const query = (url.searchParams.get('query') || '').toLowerCase()
      const category = url.searchParams.get('category') || ''
      const items = plugins.filter((item) => (!query || `${item.name}${item.description}`.toLowerCase().includes(query)) && (!category || item.category === category))
      return json(route, { items, totalCount: items.length, categories: ['办公协作', '知识管理'], sources: ['official'] })
    }
    if (path === '/integrations/installations' && method === 'GET') return json(route, installed ? [installation] : [])
    if (path === '/integrations/provider-configs') return json(route, [])
    if (path === '/integrations/setup-status') return json(route, { items: [] })
    if (path === '/integrations/connections') return json(route, [])
    if (path === '/integrations/action-bindings') return json(route, [])

    requests.push({ method, path, body })
    if (path === '/integrations/installations' && method === 'POST') return json(route, installation)
    return json(route, {})
  })
}

test.describe('FR-070-05 integrations baseline', () => {
  test.use({ viewport: { width: 1440, height: 900 } })

  test.beforeEach(async ({ context, page }) => {
    await context.addCookies([{
      name: 'qianzhi_access_token', value: 'integrations-baseline-session', domain: 'localhost', path: '/',
    }, {
      name: 'qianzhi_csrf_token', value: 'integrations-baseline-csrf', domain: 'localhost', path: '/',
    }])
    await page.addInitScript((workspaceId) => localStorage.setItem('qianzhi_workspace_id', workspaceId), workspace.id)
  })

  test('keeps the integrations marketplace visual baseline', async ({ page }) => {
    await installIntegrationApi(page, [])
    await page.goto('/integrations')
    await expect(page.getByRole('heading', { name: '2 个插件' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Gmail' })).toBeVisible()
    await expect.poll(() => page.locator('.marketplaceGrid img').evaluateAll((images) => images.every((image) => (image as HTMLImageElement).complete && (image as HTMLImageElement).naturalWidth > 0))).toBe(true)
    await expect(page).toHaveScreenshot('integrations-marketplace-page.png', { animations: 'disabled', fullPage: true })
  })

  test('keeps marketplace search, category filtering and detail dismissal', async ({ page }) => {
    await installIntegrationApi(page, [])
    await page.goto('/integrations')
    await page.getByLabel('搜索插件').fill('Notion')
    await expect(page.getByRole('heading', { name: 'Notion' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Gmail' })).toHaveCount(0)
    await page.getByLabel('搜索插件').fill('')
    await page.getByLabel('按分类筛选').selectOption('办公协作')
    await expect(page.getByRole('heading', { name: 'Gmail' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Notion' })).toHaveCount(0)
    await page.locator('.marketplaceCard').filter({ hasText: 'Gmail' }).click()
    await expect(page.getByLabel('Gmail 插件详情')).toBeVisible()
    await page.getByLabel('关闭详情').click()
    await expect(page.getByLabel('Gmail 插件详情')).toHaveCount(0)
  })

  test('keeps plugin installation and mine-tab contracts', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installIntegrationApi(page, requests)
    await page.goto('/integrations')
    await page.locator('.marketplaceCard').filter({ hasText: 'Gmail' }).click()
    await page.getByRole('button', { name: '安装插件' }).click()
    await expect.poll(() => requests).toContainEqual({ method: 'POST', path: '/integrations/installations', body: { pluginId: 'gmail' } })
    await page.getByRole('tab', { name: '我的' }).click()
    await expect(page.getByRole('heading', { name: '已安装插件' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Gmail' })).toBeVisible()
  })
})
