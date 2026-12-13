import { expect, test } from '@playwright/test'
import type { AgentPlan, PlanDelivery, PlanRun } from '../lib/plans'

const firstPlan: AgentPlan = {
  id: 'plan-a',
  title: '供应商周报',
  workspaceId: 'workspace-1',
  conversationId: 'shared-conversation',
  status: 'pinned',
  planRevision: 1,
  steps: [{ content: '核对交付记录' }],
}
const secondPlan: AgentPlan = { ...firstPlan, id: 'plan-b', title: '交付异常分析', planRevision: 2 }
const firstRun: PlanRun = {
  id: 'run-a',
  status: 'succeeded',
  triggerType: 'pinned_plan',
  eventSummary: '',
  conversationId: 'source-run-a',
  terminalReason: '',
  cost: {},
  startedAt: '2026-12-13T07:00:00Z',
  planRevision: 1,
  contentHash: 'plan-fingerprint-a',
}
const initialDelivery: PlanDelivery = {
  state: 'pending',
  content: '交付报告\n已核对供应商本周全部记录。',
  contentHash: 'delivery-fingerprint-a',
  canReview: true,
  reason: null,
  reviewedBy: null,
  reviewedAt: null,
}

test('按运行核对成果、确认或退回并刷新回执', async ({ context, page, baseURL }) => {
  let delivery = initialDelivery
  let returnDelivery = { ...initialDelivery, contentHash: 'delivery-fingerprint-b', content: '交付异常清单' }
  const reviews: unknown[] = []
  await context.addCookies([
    { name: 'qianzhi_access_token', value: 'synthetic-session', url: baseURL! },
    { name: 'qianzhi_csrf_token', value: 'synthetic-csrf', url: baseURL! },
  ])
  await page.route('**/api/v1/**', async (route) => {
    const path = new URL(route.request().url()).pathname.replace('/api/v1', '')
    if (path === '/auth/me') {
      await route.fulfill({ json: { id: 'reviewer-1', email: 'reviewer@example.test', name: '验收人', is_active: true } })
    } else if (path === '/auth/workspaces') {
      await route.fulfill({ json: [{ id: 'workspace-1' }] })
    } else if (path === '/agent-plans') {
      await route.fulfill({ json: { plans: [firstPlan, secondPlan], total: 2 } })
    } else if (path.endsWith('/versions')) {
      await route.fulfill({ json: { versions: [{ ...firstPlan, contentHash: firstRun.contentHash }], total: 1 } })
    } else if (path === '/agent-plans/plan-a/runs') {
      await route.fulfill({ json: { runs: [
        { ...firstRun, delivery },
        { ...firstRun, id: 'run-b', delivery: returnDelivery },
        { ...firstRun, id: 'run-old', delivery: null },
      ], total: 3 } })
    } else if (path === '/agent-plans/plan-a/runs/run-a/review') {
      reviews.push(route.request().postDataJSON())
      delivery = { ...delivery, state: 'accepted', canReview: false, reviewedBy: 'reviewer-1', reviewedAt: '2026-12-13T08:00:00Z' }
      await route.fulfill({ json: { delivery } })
    } else if (path === '/agent-plans/plan-a/runs/run-b/review') {
      reviews.push(route.request().postDataJSON())
      returnDelivery = { ...returnDelivery, state: 'returned', canReview: false, reason: '缺少原始凭证' }
      await route.fulfill({ json: { delivery: returnDelivery } })
    } else if (path === '/agent-plans/plan-b/runs') {
      await route.fulfill({ json: { runs: [], total: 0 } })
    } else if (path === '/conversations/conversations') {
      await route.fulfill({ json: { conversations: [] } })
    } else if (path === '/conversations/conversations/source-run-a/messages') {
      await route.fulfill({ json: { messages: [
        { id: 'evidence-1', role: 'user', content: '原始依据：供应商交付记录' },
      ] } })
    } else {
      await route.fulfill({ status: 404, json: { detail: 'unknown fixture' } })
    }
  })

  await page.setViewportSize({ width: 360, height: 800 })
  await page.goto('/plans')
  await expect(page.getByRole('button', { name: /交付异常分析/ })).toBeVisible()
  await page.getByRole('button', { name: /供应商周报/ }).click()
  await page.getByRole('button', { name: '运行与成果' }).click()
  const entries = page.locator('.plansRunEntry')
  await expect(entries).toHaveCount(3)
  const firstEntry = entries.nth(0)
  await firstEntry.locator('summary').click()
  await expect(firstEntry).toContainText('已核对供应商本周全部记录。')
  await expect(firstEntry.getByRole('link', { name: '查看运行会话' })).toHaveAttribute('href', '/conversations/source-run-a')
  await expect(firstEntry.getByText('plan-fingerprint-a')).toBeVisible()
  if (process.env.QIANZHI_REVIEW_SCREENSHOTS) {
    await page.setViewportSize({ width: 1280, height: 900 })
    await page.screenshot({
      path: `${process.env.QIANZHI_REVIEW_SCREENSHOTS}/plan-results-desktop.png`,
      style: 'nextjs-portal { visibility: hidden }',
    })
    await page.setViewportSize({ width: 360, height: 800 })
  }
  await firstEntry.getByRole('button', { name: /查看版本线/ }).click()
  await expect(page.locator('.plansVersionRow')).toBeFocused()
  await expect(page.getByText('核对交付记录')).toBeVisible()

  await page.getByRole('button', { name: '运行与成果' }).click()
  await firstEntry.locator('summary').click()
  await firstEntry.getByRole('button', { name: '通过验收' }).click()
  await expect(page.getByRole('dialog', { name: '确认通过验收' })).toBeVisible()
  if (process.env.QIANZHI_REVIEW_SCREENSHOTS) {
    await page.screenshot({
      path: `${process.env.QIANZHI_REVIEW_SCREENSHOTS}/plan-review-mobile.png`,
      style: 'nextjs-portal { visibility: hidden }',
    })
  }
  expect(reviews).toHaveLength(0)
  await page.getByRole('button', { name: '确认通过', exact: true }).click()
  await expect(firstEntry.getByText('验收通过', { exact: true })).toBeVisible()

  const secondEntry = entries.nth(1)
  await secondEntry.locator('summary').click()
  await secondEntry.getByRole('button', { name: '退回', exact: true }).click()
  const submitReturn = page.getByRole('button', { name: '确认退回' })
  await expect(submitReturn).toBeDisabled()
  await page.getByLabel('退回原因').fill('缺少原始凭证')
  await submitReturn.click()
  await expect(secondEntry.getByText('退回原因 · 缺少原始凭证')).toBeVisible()
  expect(reviews).toEqual([
    { decision: 'accepted', contentHash: 'delivery-fingerprint-a' },
    { decision: 'returned', contentHash: 'delivery-fingerprint-b', reason: '缺少原始凭证' },
  ])

  const olderEntry = entries.nth(2)
  await olderEntry.locator('summary').click()
  await expect(olderEntry.getByText('执行成功')).toBeVisible()
  await expect(olderEntry.getByText('未找到可查看的成果。')).toBeVisible()
  await expect(olderEntry.getByRole('button', { name: '通过验收' })).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)

  await page.getByRole('button', { name: '刷新运行' }).click()
  await expect(firstEntry.getByText('验收通过', { exact: true })).toBeVisible()
  await expect(secondEntry.getByText('已退回', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: /交付异常分析/ }).click()
  await page.getByRole('button', { name: '运行与成果' }).click()
  await expect(page.getByText('暂无运行记录。')).toBeVisible()
  await expect(entries).toHaveCount(0)

  await page.getByRole('button', { name: /供应商周报/ }).click()
  await page.getByRole('button', { name: '运行与成果' }).click()
  await firstEntry.locator('summary').click()
  await firstEntry.getByRole('link', { name: '查看运行会话' }).click()
  await expect(page).toHaveURL(/\/conversations\/source-run-a$/, { timeout: 30000 })
  await expect(page.locator('#chat-message-evidence-1')).toContainText('原始依据：供应商交付记录', { timeout: 30000 })
})

test('运行错误可重试，验收冲突须重新加载', async ({ context, page, baseURL }) => {
  let runGetCount = 0
  let reviewCount = 0
  await context.addCookies([
    { name: 'qianzhi_access_token', value: 'synthetic-session', url: baseURL! },
    { name: 'qianzhi_csrf_token', value: 'synthetic-csrf', url: baseURL! },
  ])
  await page.route('**/api/v1/**', async (route) => {
    const path = new URL(route.request().url()).pathname.replace('/api/v1', '')
    if (path === '/auth/me') {
      await route.fulfill({ json: { id: 'reviewer-1', email: 'reviewer@example.test', name: '验收人', is_active: true } })
    } else if (path === '/auth/workspaces') {
      await route.fulfill({ json: [{ id: 'workspace-1' }] })
    } else if (path === '/agent-plans') {
      await route.fulfill({ json: { plans: [firstPlan], total: 1 } })
    } else if (path.endsWith('/versions')) {
      await route.fulfill({ json: { versions: [], total: 0 } })
    } else if (path === '/agent-plans/plan-a/runs') {
      runGetCount += 1
      if (runGetCount === 1) {
        await route.fulfill({ status: 500, json: { detail: '运行服务暂不可用' } })
      } else {
        const delivery = reviewCount ? { ...initialDelivery, state: 'returned', canReview: false } : initialDelivery
        await route.fulfill({ json: { runs: [{ ...firstRun, delivery }], total: 1 } })
      }
    } else if (path.endsWith('/review')) {
      reviewCount += 1
      await route.fulfill({ status: 409, json: { detail: 'review conflict' } })
    } else {
      await route.fulfill({ status: 404, json: { detail: 'unknown fixture' } })
    }
  })

  await page.goto('/plans')
  await page.getByRole('button', { name: /供应商周报/ }).click()
  await page.getByRole('button', { name: '运行与成果' }).click()
  await expect(page.getByRole('alert').filter({ hasText: '运行加载失败' })).toContainText('运行服务暂不可用')
  await expect(page.getByText('暂无运行记录。')).toHaveCount(0)
  await page.getByRole('button', { name: '重试' }).click()
  await page.locator('.plansRunEntry summary').click()
  await page.getByRole('button', { name: '通过验收' }).click()
  await page.getByRole('button', { name: '确认通过', exact: true }).click()
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText('请重新加载本次运行')
  await expect(page.getByRole('button', { name: '确认通过', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: '重新加载运行' }).click()
  await expect(page.getByText('已退回', { exact: true })).toBeVisible()
  expect(reviewCount).toBe(1)
})
