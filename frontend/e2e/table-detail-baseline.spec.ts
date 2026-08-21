import { expect, test, type Page, type Route } from '@playwright/test'

const tableId = 'table-baseline-1'
const table = {
  id: tableId,
  workspaceId: 'table-workspace-1',
  name: '客户线索表',
  description: '数据表详情视觉基线',
  schema: {
    columns: [
      { id: 'name', name: '客户名称', type: 'text', required: true },
      { id: 'score', name: '意向分数', type: 'number' },
      { id: 'active', name: '已联系', type: 'boolean' },
    ],
  },
  metadata: { columnOrder: ['name', 'score', 'active'], pinnedColumns: [] },
  rowCount: 2,
  maxRows: 10000,
}
const rows = [
  { id: 'row-1', tableId, data: { name: '启源科技', score: 92, active: true }, position: 0, orderKey: 'a' },
  { id: 'row-2', tableId, data: { name: '千智制造', score: 76, active: false }, position: 1, orderKey: 'b' },
]

type CapturedRequest = { method: string; path: string; body: unknown }

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({ status, contentType: 'application/json; charset=utf-8', body: JSON.stringify(body) })
}

async function installTableApi(page: Page, requests: CapturedRequest[]) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname.replace('/api/v1', '')
    const method = request.method()
    let body: unknown
    try { body = method === 'GET' ? undefined : request.postDataJSON() } catch { body = undefined }

    if (path === `/tables/${tableId}` && method === 'GET') return json(route, table)
    if (path === `/tables/${tableId}/rows/query` && method === 'POST') {
      return json(route, { rows, rowCount: rows.length, totalCount: rows.length, limit: 1000, offset: 0 })
    }
    if (path === `/tables/${tableId}/rows` && method === 'POST') {
      requests.push({ method, path, body })
      return json(route, {
        row: { id: 'row-3', tableId, data: { name: '', score: null, active: false }, position: 2, orderKey: 'c', isDraft: true },
      })
    }

    requests.push({ method, path, body })
    return json(route, { ok: true })
  })
}

test.describe('FR-070-07 table detail baseline', () => {
  test.use({ viewport: { width: 1440, height: 900 } })

  test.beforeEach(async ({ context, page }) => {
    await context.addCookies([
      { name: 'qianzhi_access_token', value: 'table-baseline-session', domain: 'localhost', path: '/' },
      { name: 'qianzhi_csrf_token', value: 'table-baseline-csrf', domain: 'localhost', path: '/' },
    ])
    await page.addInitScript(() => localStorage.setItem('qianzhi_workspace_id', 'table-workspace-1'))
  })

  test('keeps the table detail visual baseline', async ({ page }) => {
    await installTableApi(page, [])
    await page.goto(`/tables/${tableId}`)
    await expect(page.getByText('启源科技', { exact: true })).toBeVisible()
    await expect(page.getByText('千智制造', { exact: true })).toBeVisible()
    await expect(page).toHaveScreenshot('table-detail-page.png', { animations: 'disabled', fullPage: true })
  })

  test('keeps find and draft-row interaction contracts', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installTableApi(page, requests)
    await page.goto(`/tables/${tableId}`)
    await expect(page.getByText('启源科技', { exact: true })).toBeVisible()

    await page.getByTitle('查找').click()
    await page.getByPlaceholder('查找表格内容...').fill('千智制造')
    await expect(page.getByText('启源科技', { exact: true })).toBeHidden()
    await expect(page.getByText('千智制造', { exact: true })).toBeVisible()

    await page.getByPlaceholder('查找表格内容...').fill('')
    await page.getByRole('button', { name: '添加行' }).click()
    await expect.poll(() => requests).toContainEqual({
      method: 'POST',
      path: `/tables/${tableId}/rows`,
      body: { data: { name: null, score: null, active: null }, allowDraft: true },
    })
  })
})
