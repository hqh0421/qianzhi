import { expect, test, type Page, type Route } from '@playwright/test'

const user = { id: 'model-user-1', name: 'Model Baseline', email: 'models@example.test' }
const workspace = { id: 'model-workspace-1', name: '模型工作区', role: 'owner' }

const model = (overrides: Record<string, unknown>) => ({
  id: 'model-gpt', name: 'GPT Baseline', type: 'llm', modelId: 'gpt-baseline', baseUrl: '', fullUrl: null, apiKey: '',
  temperature: 0.7, maxTokens: 12000, contextWindow: 128000, thinkingMode: false, isDefault: true, enabled: true,
  createdAt: '2026-08-19T00:00:00Z', ...overrides,
})

const initialCatalog = {
  providers: [{
    id: 'openai', name: 'OpenAI', description: 'OpenAI 模型供应商', shortLabel: 'O', vendor: 'openai',
    supportedTypes: ['llm', 'text-embedding'], credentialBaseUrl: 'https://api.openai.com/v1', credentialFullUrl: false,
    credentialApiKey: '********', docsUrl: 'https://platform.openai.com/docs',
    models: [model({}), model({ id: 'model-mini', name: 'GPT Mini', modelId: 'gpt-mini', isDefault: false })],
  }, {
    id: 'cohere', name: 'Cohere', description: 'Cohere 模型供应商', shortLabel: 'C', vendor: 'openai-compatible',
    supportedTypes: ['rerank'], credentialBaseUrl: 'https://api.cohere.com/v1', credentialFullUrl: false,
    credentialApiKey: '', docsUrl: 'https://docs.cohere.com',
    models: [model({ id: 'model-rerank', name: 'Cohere Rerank', type: 'rerank', modelId: 'rerank-v3', isDefault: true })],
  }, {
    id: 'deepseek', name: 'DeepSeek', description: 'DeepSeek 模型供应商', shortLabel: 'D', vendor: 'openai-compatible',
    supportedTypes: ['llm'], credentialBaseUrl: 'https://api.deepseek.com/v1', credentialFullUrl: false,
    credentialApiKey: '', docsUrl: 'https://api-docs.deepseek.com', models: [],
  }],
  updatedAt: '2026-08-19T00:00:00Z',
}

type CapturedRequest = { method: string; path: string; body: unknown }

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({ status, contentType: 'application/json; charset=utf-8', body: JSON.stringify(body) })
}

function catalogWithDefault(body: { modelId: string; modelType: string }) {
  return {
    ...initialCatalog,
    providers: initialCatalog.providers.map((provider) => ({
      ...provider,
      models: provider.models.map((item) => ({
        ...item,
        isDefault: item.type === body.modelType ? item.id === body.modelId : item.isDefault,
      })),
    })),
  }
}

async function installModelApi(page: Page, requests: CapturedRequest[]) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname.replace('/api/v1', '')
    const method = request.method()
    const body = method === 'GET' ? undefined : request.postDataJSON()

    if (path === '/auth/me') return json(route, user)
    if (path === '/auth/workspaces') return json(route, [workspace])
    if (path === '/model/catalog' && method === 'GET') return json(route, { catalog: initialCatalog })

    requests.push({ method, path, body })
    if (path === '/model/catalog' && method === 'PUT') return json(route, { catalog: body })
    if (path === '/model/providers/test') return json(route, { ok: true, message: '连接测试通过' })
    if (path === '/model/catalog/default') return json(route, { ok: true, catalog: catalogWithDefault(body as { modelId: string; modelType: string }) })
    if (path.endsWith('/enabled')) return json(route, { ok: true, enabled: (body as { enabled: boolean }).enabled, catalog: initialCatalog })
    return json(route, {})
  })
}

test.describe('FR-070-04 model settings baseline', () => {
  test.use({ viewport: { width: 1440, height: 900 } })

  test.beforeEach(async ({ context, page }) => {
    await context.addCookies([{
      name: 'qianzhi_access_token', value: 'models-baseline-session', domain: 'localhost', path: '/',
    }, {
      name: 'qianzhi_csrf_token', value: 'models-baseline-csrf', domain: 'localhost', path: '/',
    }])
    await page.addInitScript((workspaceId) => localStorage.setItem('qianzhi_workspace_id', workspaceId), workspace.id)
  })

  test('keeps the model settings visual baseline', async ({ page }) => {
    await installModelApi(page, [])
    await page.goto('/settings/models')
    await expect(page.getByRole('heading', { name: '设置默认模型' })).toBeVisible()
    await expect(page.getByText('GPT Baseline')).toBeVisible()
    await expect(page).toHaveScreenshot('model-settings-page.png', { animations: 'disabled', fullPage: true })
  })

  test('keeps provider search, type filters and modal overlay cancellation', async ({ page }) => {
    await installModelApi(page, [])
    await page.goto('/settings/models')
    const search = page.getByLabel('搜索可选供应商')
    await search.fill('DeepSeek')
    await expect(page.locator('.catalogProviderItem')).toHaveCount(1)
    await page.getByRole('group', { name: '按模型类型筛选' }).getByRole('button', { name: /^Rerank/ }).click()
    await expect(page.getByText('没有匹配的供应商')).toBeVisible()
    await search.fill('')
    await expect(page.locator('.catalogProviderItem')).toHaveCount(1)
    await expect(page.locator('.catalogProviderItem').filter({ hasText: 'Cohere' })).toBeVisible()

    await page.getByRole('group', { name: '按模型类型筛选' }).getByRole('button', { name: /^All/ }).click()
    await page.locator('.catalogProviderItem').filter({ hasText: 'DeepSeek' }).click()
    await expect(page.getByRole('dialog', { name: '添加模型' })).toBeVisible()
    await page.locator('.modalOverlay').click({ position: { x: 4, y: 4 } })
    await expect(page.getByRole('dialog', { name: '添加模型' })).toHaveCount(0)
  })

  test('keeps model creation, catalog persistence and automatic test payloads', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installModelApi(page, requests)
    await page.goto('/settings/models')
    await page.locator('.catalogProviderItem').filter({ hasText: 'DeepSeek' }).getByRole('button', { name: '添加' }).click()
    const dialog = page.getByRole('dialog', { name: '添加模型' })
    await dialog.getByRole('textbox', { name: '显示名称' }).fill('DeepSeek Chat')
    await dialog.getByRole('textbox', { name: '模型标识' }).fill('deepseek-chat')
    await dialog.getByRole('button', { name: '添加', exact: true }).click()
    await expect(dialog).toHaveCount(0)
    await expect.poll(() => requests.filter((item) => item.path === '/model/providers/test').length).toBe(1)

    const save = requests.find((item) => item.path === '/model/catalog')!
    expect(save.method).toBe('PUT')
    const savedProvider = (save.body as typeof initialCatalog).providers.find((provider) => provider.id === 'deepseek')!
    expect(savedProvider.models[0]).toMatchObject({
      name: 'DeepSeek Chat', modelId: 'deepseek-chat', type: 'llm', baseUrl: '', fullUrl: null, enabled: true, isDefault: false,
    })
    const autoTest = requests.find((item) => item.path === '/model/providers/test')!
    expect(autoTest.body).toMatchObject({
      providerId: 'deepseek', modelType: 'llm', baseUrl: 'https://api.deepseek.com/v1', fullUrl: false,
      model: 'deepseek-chat', apiKey: '', thinkingMode: false,
    })
  })

  test('keeps manual test, default selection and model toggle contracts', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installModelApi(page, requests)
    await page.goto('/settings/models')
    const card = page.locator('.providerCard').filter({ hasText: 'OpenAI' })
    await card.getByRole('button', { name: '展示更多模型' }).click()
    await card.getByLabel('测试 GPT Baseline 连接').click()
    await expect(card.getByRole('status')).toContainText('连接测试通过')

    await page.getByRole('button', { name: '默认 LLM 模型' }).click()
    await page.getByRole('option', { name: /GPT Mini/ }).click()
    await expect.poll(() => requests.filter((item) => item.path === '/model/catalog/default').length).toBe(1)

    await card.getByRole('switch', { name: '已启用' }).first().click()
    expect(requests).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: 'PATCH', path: '/model/catalog/models/model-gpt/enabled', body: { enabled: false } }),
      expect.objectContaining({ method: 'PUT', path: '/model/catalog/default', body: { modelId: 'model-mini', modelType: 'llm' } }),
    ]))
    const tests = requests.filter((item) => item.path === '/model/providers/test')
    expect(tests).toHaveLength(2)
    expect(tests[0].body).toMatchObject({ providerId: 'openai', model: 'gpt-baseline', modelId: 'model-gpt' })
    expect(tests[1].body).toMatchObject({ providerId: 'openai', model: 'gpt-mini', modelId: 'model-mini' })
  })

  test('keeps credential save and model deletion confirmation contracts', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installModelApi(page, requests)
    await page.goto('/settings/models')
    const card = page.locator('.providerCard').filter({ hasText: 'OpenAI' })
    await card.getByRole('button', { name: '展示更多模型' }).click()
    await card.getByLabel('配置 OpenAI 实例').click()
    const credentialDialog = page.getByRole('dialog', { name: '配置供应商凭据' })
    await credentialDialog.getByPlaceholder('sk-...').fill('new-secret')
    await credentialDialog.getByRole('button', { name: '保存凭据' }).click()
    await expect(credentialDialog).toHaveCount(0)
    await expect.poll(() => requests.filter((item) => item.path === '/model/providers/test').length).toBe(2)

    await card.getByLabel('删除 GPT Baseline').click()
    const deleteDialog = page.getByRole('alertdialog', { name: '删除模型配置？' })
    await expect(deleteDialog).toContainText('GPT Baseline')
    await deleteDialog.getByRole('button', { name: '确认删除' }).click()

    const catalogWrites = requests.filter((item) => item.path === '/model/catalog')
    expect(catalogWrites).toHaveLength(2)
    const credentialProvider = (catalogWrites[0].body as typeof initialCatalog).providers.find((provider) => provider.id === 'openai')!
    expect(credentialProvider.credentialApiKey).toBe('new-secret')
    const afterDelete = (catalogWrites[1].body as typeof initialCatalog).providers.find((provider) => provider.id === 'openai')!
    expect(afterDelete.models.some((item) => item.id === 'model-gpt')).toBe(false)
  })
})
