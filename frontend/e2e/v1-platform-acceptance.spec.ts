import { expect, test } from '@playwright/test'

test.describe('V1 平台整体验收', () => {
  test('注册后可恢复登录态并贯通核心模块', async ({ page }) => {
    const nonce = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    const email = `v1-acceptance-${nonce}@example.test`
    const workspace = `V1 验收工作区 ${nonce}`

    await page.goto('/login')
    await page.getByTestId('auth-toggle-register').click()
    await page.getByPlaceholder('你的姓名').fill('V1 验收用户')
    await page.getByPlaceholder('例如：我的智能工作台').fill(workspace)
    await page.getByPlaceholder('name@example.com').fill(email)
    await page.getByPlaceholder('至少 12 位字符').fill(`Qianzhi-${nonce}-Pass!`)
    await page.getByTestId('auth-submit').click()

    await expect(page).toHaveURL(/\/chat\/new$/, { timeout: 30_000 })
    await expect(page.getByTitle('新对话')).toBeVisible()
    await expect(page.getByTitle('工作流列表')).toBeVisible()
    await expect(page.getByTitle('知识库')).toBeVisible()
    await expect(page.getByTitle('文件库')).toBeVisible()

    await page.reload()
    await expect(page.getByTitle('新对话')).toBeVisible({ timeout: 20_000 })
    expect(await page.evaluate(() => localStorage.getItem('qianzhi_auth_token'))).toBeNull()

    const modules = [
      ['/files', /文件/],
      ['/knowledge', /知识库/],
      ['/tables', /数据表/],
      ['/workflow-apps', /流程应用/],
      ['/integrations', /集成/],
      ['/logs', /运行/],
      ['/settings/models', /模型/],
    ] as const
    for (const [path, heading] of modules) {
      await page.goto(path)
      await expect(page.locator('body')).toContainText(heading)
      await expect(page).not.toHaveURL(/\/login(?:\?|$)/)
    }

    await page.goto('/agents')
    await expect(page.getByRole('heading', { name: '智能体', exact: true })).toBeVisible()
    await page.getByRole('button', { name: /新建智能体/ }).click()
    const agentName = `验收智能体 ${nonce}`
    await page.getByPlaceholder('智能体名称').fill(agentName)
    await page.getByPlaceholder('分类，例如：市场营销').fill('整体验收')
    await page.getByPlaceholder('一句话说明它能完成什么').fill('验证用户智能体跨请求持久化。')
    await page.getByPlaceholder('智能体指令：目标、边界、执行要求和输出格式').fill('只回答验收请求，不调用外部工具。')
    await page.getByRole('button', { name: '保存草稿' }).click()
    await expect(page.getByRole('heading', { name: agentName })).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { name: agentName })).toBeVisible()
  })

  test('未登录访问受保护页面会回到登录页', async ({ page }) => {
    await page.goto('/agents')
    await expect(page).toHaveURL(/\/login\?next=%2Fagents$/, { timeout: 20_000 })
  })
})
