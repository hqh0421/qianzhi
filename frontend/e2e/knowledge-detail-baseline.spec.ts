import { expect, test, type Page, type Route } from '@playwright/test'

const kbId = 'knowledge-baseline-1'
const knowledgeBase = {
  id: kbId,
  name: '产品知识库',
  description: '知识库详情视觉基线',
  embedding_model: 'text-embedding-baseline',
  embedding_provider: 'baseline',
  indexing_technique: 'high_quality',
  parser_id: 'paddle_ocr',
  enabled: true,
  retrieval_config: { retrieval_method: 'hybrid_search', top_k: 5, vector_weight: 0.7, keyword_weight: 0.3 },
}
const documentItem = {
  id: 'document-1', name: '产品手册.pdf', source_type: 'upload', status: 'completed', word_count: 1280,
  token_count: 640, hit_count: 12, error_message: '', enabled: true, created_at: '2026-08-20T08:00:00Z', path: '/baseline.pdf',
}
const segment = {
  id: 'segment-1', content: '千智启源产品知识库基线内容。', content_type: 'text', token_count: 16,
  hit_count: 3, enabled: true, position: 0, created_at: '2026-08-20T08:00:00Z', keywords: ['产品', '知识库'],
}

type CapturedRequest = { method: string; path: string; body: unknown }

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({ status, contentType: 'application/json; charset=utf-8', body: JSON.stringify(body) })
}

async function installKnowledgeApi(page: Page, requests: CapturedRequest[]) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname.replace('/api/v1', '')
    const method = request.method()
    let body: unknown
    try { body = method === 'GET' ? undefined : request.postDataJSON() } catch { body = undefined }

    if (path === `/knowledge-bases/${kbId}` && method === 'GET') return json(route, knowledgeBase)
    if (path === `/knowledge-bases/${kbId}/documents` && method === 'GET') return json(route, { items: [documentItem], total: 1 })
    if (path === `/knowledge-bases/documents/${documentItem.id}/segments` && method === 'GET') return json(route, { items: [segment], total: 1 })
    if (path === '/model/embedding-models') return json(route, [{ id: 'embedding-1', name: 'Baseline Embedding', provider: 'baseline', model: 'text-embedding-baseline', is_default: true }])
    if (path === '/model/rerank-models') return json(route, [])
    if (path === `/knowledge-bases/${kbId}/process-rule` && method === 'GET') return json(route, { mode: 'general', rules: { strategy: 'recursive', separator: '\n', chunk_size: 1000, overlap: 100 } })

    requests.push({ method, path, body })
    return json(route, { ok: true })
  })
}

test.describe('FR-070-06 knowledge detail baseline', () => {
  test.use({ viewport: { width: 1440, height: 900 } })

  test.beforeEach(async ({ context, page }) => {
    await context.addCookies([{ name: 'qianzhi_access_token', value: 'knowledge-baseline-session', domain: 'localhost', path: '/' }, { name: 'qianzhi_csrf_token', value: 'knowledge-baseline-csrf', domain: 'localhost', path: '/' }])
    await page.addInitScript(() => localStorage.setItem('qianzhi_workspace_id', 'knowledge-workspace-1'))
  })

  test('keeps the knowledge detail visual baseline', async ({ page }) => {
    await installKnowledgeApi(page, [])
    await page.goto(`/knowledge/${kbId}`)
    await expect(page.getByText('产品知识库', { exact: true })).toBeVisible()
    await expect(page.getByText('产品手册.pdf', { exact: true })).toBeVisible()
    await expect(page).toHaveScreenshot('knowledge-detail-page.png', { animations: 'disabled', fullPage: true })
  })

  test('keeps manual document and segment interaction contracts', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installKnowledgeApi(page, requests)
    await page.goto(`/knowledge/${kbId}`)
    await page.getByRole('button', { name: /添加文本/ }).click()
    await page.getByPlaceholder('例如：FAQ文档').fill('FAQ')
    await page.getByPlaceholder('粘贴或输入文档内容...').fill('基线 FAQ 内容')
    await page.getByRole('button', { name: '添加', exact: true }).click()
    await expect.poll(() => requests).toContainEqual({ method: 'POST', path: `/knowledge-bases/${kbId}/documents/manual`, body: { name: 'FAQ', content: '基线 FAQ 内容' } })

    await page.getByTitle('查看片段').click()
    await expect(page.getByText('段落 #1')).toBeVisible()
    await page.getByTitle('编辑').click()
    await page.locator('.kdModalSegEdit textarea').first().fill('更新后的基线内容')
    await page.getByRole('button', { name: /保存/ }).click()
    await expect.poll(() => requests.some((item) => item.method === 'PUT' && item.path === `/knowledge-bases/segments/${segment.id}`)).toBe(true)
  })

  test('keeps settings loading and dirty-state behavior', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installKnowledgeApi(page, requests)
    await page.goto(`/knowledge/${kbId}`)
    await page.getByRole('button', { name: /设置/ }).click()
    await expect(page.getByRole('heading', { name: '知识库设置' })).toBeVisible()
    await page.locator('.kdSettingsField').filter({ hasText: '名称' }).locator('input').fill('产品知识库（修改）')
    await expect(page.getByText('未保存的修改')).toBeVisible()
    await expect(page.getByRole('button', { name: '保存设置' })).toBeEnabled()
  })
})