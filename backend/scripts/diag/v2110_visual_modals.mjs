import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')

const BASE_URL = process.env.BASE_URL || 'http://localhost'
const EMAIL = process.env.SMOKE_EMAIL || 'smoke-v2110@example.test'
const PASSWORD = process.env.SMOKE_PASSWORD || 'Smoke#2110xyz'
const OUT_DIR = 'D:/AI/Qianzhi/backend/output/acceptance-shots'
const SUFFIX = process.env.SHOT_SUFFIX || '-v3'

fs.mkdirSync(OUT_DIR, { recursive: true })

const json = (body) => ({
  status: 200,
  contentType: 'application/json',
  body: JSON.stringify(body),
})

// Mock a bound workspace with a populated tree so the directory row/modal states render.
const GROUPS = [
  { name: 'hq', displayName: '总部' },
  { name: 'rd', displayName: '研发中心', parentId: 'hq' },
  { name: 'fe', displayName: '前端组', parentId: 'rd' },
  { name: 'be', displayName: '后端组', parentId: 'rd' },
  { name: 'sales', displayName: '销售部', parentId: 'hq' },
]

// Mock one trigger + a few runs so the list card + history modal render.
const TRIGGER = {
  id: 'trg_demo',
  name: '每日经营日报',
  triggerType: 'cron',
  scheduleType: 'daily',
  timeOfDay: '09:00',
  timezone: 'Asia/Shanghai',
  enabled: true,
  status: 'active',
  targetType: 'workflow',
  targetId: 'wf_001',
  nextRunAt: new Date(Date.now() + 86400000).toISOString(),
  lastRunAt: new Date(Date.now() - 86400000).toISOString(),
  lastStatus: 'succeeded',
}
const RUNS = [
  { id: 'r1', status: 'succeeded', eventSummary: '定时触发 09:00', startedAt: new Date(Date.now() - 86400000).toISOString(), cost: { duration_ms: 4321 }, conversationId: 'c_1' },
  { id: 'r2', status: 'failed', eventSummary: '定时触发 09:00', startedAt: new Date(Date.now() - 2 * 86400000).toISOString(), cost: { duration_ms: 12000 }, terminalReason: 'budget_max_steps' },
  { id: 'r3', status: 'running', eventSummary: '手动立即运行', startedAt: new Date().toISOString() },
]

async function run() {
  const browser = await chromium.launch({ headless: true })
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await context.newPage()

  await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' })
  await page.waitForSelector('input[name="email"]:not([disabled])', { timeout: 15000 })
  await page.fill('input[name="email"]', EMAIL)
  await page.fill('input[name="password"]', PASSWORD)
  await Promise.all([
    page.waitForURL((u) => !u.pathname.startsWith('/login'), { timeout: 20000 }),
    page.click('[data-testid="auth-submit"]'),
  ])
  await page.waitForLoadState('networkidle')

  // ---- Directory with mocked bound tree ----
  await page.route('**/api/v1/directory/tree*', (r) => r.fulfill(json({ enabled: true, stale: false, org: 'edu-demo', groups: GROUPS })))
  await page.route('**/api/v1/directory/binding', (r) =>
    r.request().method() === 'GET'
      ? r.fulfill(json({ bound: true, casdoorOrgName: 'edu-demo' }))
      : r.fulfill(json({ bound: true, casdoorOrgName: 'edu-demo' })),
  )
  await page.route('**/api/v1/directory/groups**', (r) => r.fulfill(json({ ok: true })))
  await page.route('**/api/v1/directory/refresh', (r) => r.fulfill(json({ enabled: true, groups: GROUPS })))

  await page.goto(`${BASE_URL}/directory`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.dirRow', { timeout: 10000 })
  await page.waitForTimeout(400)
  await page.screenshot({ path: path.join(OUT_DIR, `05-directory-populated${SUFFIX}.png`), fullPage: true })

  const row = (name) => page.locator('.dirRow').filter({ has: page.locator('.dirName', { hasText: name }) })

  // Edit modal
  await row('研发中心').locator('button', { hasText: '改名' }).click()
  await page.waitForTimeout(300)
  await page.screenshot({ path: path.join(OUT_DIR, `05b-directory-edit-modal${SUFFIX}.png`), fullPage: true })
  await page.locator('.dirForm .dirIconButton').click()
  await page.waitForTimeout(200)

  // Create child modal
  await row('总部').locator('button', { hasText: '子分组' }).click()
  await page.waitForTimeout(300)
  await page.screenshot({ path: path.join(OUT_DIR, `05c-directory-child-modal${SUFFIX}.png`), fullPage: true })
  await page.locator('.dirForm .dirIconButton').click()
  await page.waitForTimeout(200)

  // Member modal
  await row('前端组').locator('button', { hasText: '成员归属' }).click()
  await page.waitForTimeout(300)
  await page.screenshot({ path: path.join(OUT_DIR, `05d-directory-member-modal${SUFFIX}.png`), fullPage: true })
  await page.locator('.dirForm .dirIconButton').click()

  // Stale banner
  await page.unroute('**/api/v1/directory/tree*')
  await page.route('**/api/v1/directory/tree*', (r) => r.fulfill(json({ enabled: true, stale: true, groups: GROUPS })))
  await page.goto(`${BASE_URL}/directory`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(600)
  await page.screenshot({ path: path.join(OUT_DIR, `05e-directory-stale${SUFFIX}.png`), fullPage: true })

  // ---- Triggers with mocked list + runs ----
  await page.route('**/api/v1/agent-triggers', (r) =>
    r.request().method() === 'GET' ? r.fulfill(json({ items: [TRIGGER], total: 1 })) : r.continue(),
  )
  await page.route('**/api/v1/agent-triggers/trg_demo/runs*', (r) => r.fulfill(json({ items: RUNS, total: RUNS.length })))
  await page.route('**/api/v1/agent-triggers/trg_demo/stats*', (r) =>
    r.fulfill(json({ month: '2026-12', runs: 12, budget: { used: 12, monthlyBudgetRuns: 50, alerts: { at80: false, at100: false } } })),
  )

  await page.goto(`${BASE_URL}/triggers`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.triggersCard', { timeout: 10000 })
  await page.waitForTimeout(400)
  await page.screenshot({ path: path.join(OUT_DIR, `06-triggers-populated${SUFFIX}.png`), fullPage: true })

  await page.locator('.triggersCard button', { hasText: '运行历史' }).click()
  await page.waitForSelector('.triggersHistory', { timeout: 5000 })
  await page.waitForTimeout(300)
  await page.screenshot({ path: path.join(OUT_DIR, `06b-triggers-history${SUFFIX}.png`), fullPage: true })

  // close via icon button
  await page.locator('.triggersHistory .triggersIconButton').click()
  await page.waitForTimeout(200)
  const closed = (await page.locator('.triggersHistory').count()) === 0

  // ---- Narrow viewport (768) populated states for overflow ----
  await page.setViewportSize({ width: 768, height: 900 })
  await page.goto(`${BASE_URL}/triggers`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(500)
  await page.screenshot({ path: path.join(OUT_DIR, `07-triggers-768${SUFFIX}.png`), fullPage: true })
  const trigOverflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)
  await page.goto(`${BASE_URL}/directory`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(500)
  await page.screenshot({ path: path.join(OUT_DIR, `08-directory-768${SUFFIX}.png`), fullPage: true })
  const dirOverflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)

  await browser.close()
  console.log(JSON.stringify({ historyClosedViaIcon: closed, trigOverflow768: trigOverflow, dirOverflow768: dirOverflow }, null, 2))
}

run().catch((err) => {
  console.error(err)
  process.exit(1)
})
