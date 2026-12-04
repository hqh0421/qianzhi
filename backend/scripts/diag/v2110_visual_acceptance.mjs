import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')

const BASE_URL = process.env.BASE_URL || 'http://localhost'
const EMAIL = process.env.SMOKE_EMAIL || 'smoke-v2110@example.test'
const PASSWORD = process.env.SMOKE_PASSWORD || 'Smoke#2110xyz'
const OUT_DIR = process.env.OUT_DIR || path.resolve('D:/AI/Qianzhi/backend/output/acceptance-shots')
const SUFFIX = process.env.SHOT_SUFFIX || ''

fs.mkdirSync(OUT_DIR, { recursive: true })

function shotPath(name) {
  return path.join(OUT_DIR, `${name}${SUFFIX}.png`)
}

async function collectMetrics(page) {
  return page.evaluate(() => {
    const main = document.querySelector('main')
    const h1 = document.querySelector('h1')
    const primaryBtn = document.querySelector('[class*="ButtonPrimary"]')
    const secBtn = document.querySelector('button[class*="Button"]:not([class*="ButtonPrimary"])')
    const icon = document.querySelector('[class*="ResourceIcon"]')
    const breadcrumb = document.querySelector('[class*="TopBreadcrumb"]')
    const cards = Array.from(document.querySelectorAll('section[class*="Card"]'))
    const cs = (el) => (el ? getComputedStyle(el) : null)
    return {
      url: location.href,
      docOverflowX: document.documentElement.scrollWidth > document.documentElement.clientWidth,
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth,
      mainBg: cs(main)?.backgroundColor,
      mainPadding: cs(main)?.padding,
      h1Text: h1?.textContent?.trim(),
      h1FontSize: cs(h1)?.fontSize,
      h1FontWeight: cs(h1)?.fontWeight,
      iconSize: icon ? `${cs(icon).width}x${cs(icon).height}` : null,
      iconRadius: cs(icon)?.borderRadius,
      iconBg: cs(icon)?.backgroundImage || cs(icon)?.backgroundColor,
      iconColor: cs(icon)?.color,
      breadcrumbText: breadcrumb?.textContent?.replace(/\s+/g, ' ').trim(),
      breadcrumbFontSize: cs(breadcrumb)?.fontSize,
      primaryBtnBg: cs(primaryBtn)?.backgroundColor,
      primaryBtnHeight: primaryBtn ? Math.round(primaryBtn.getBoundingClientRect().height) : null,
      secBtnBg: cs(secBtn)?.backgroundColor,
      secBtnBorder: cs(secBtn)?.borderColor,
      secBtnHeight: secBtn ? Math.round(secBtn.getBoundingClientRect().height) : null,
      cardCount: cards.length,
      cardRadius: cs(cards[0])?.borderRadius,
      cardBorder: cs(cards[0])?.borderColor,
      cardBg: cs(cards[0])?.backgroundColor,
      cardWidth: cards[0] ? Math.round(cards[0].getBoundingClientRect().width) : null,
    }
  })
}

async function run() {
  const browser = await chromium.launch({ headless: true })
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await context.newPage()

  const consoleErrors = []
  const failedRequests = []
  page.on('pageerror', (err) => consoleErrors.push({ url: page.url(), message: String(err) }))
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push({ url: page.url(), message: msg.text() })
  })
  page.on('response', (res) => {
    if (res.status() >= 400 && !res.url().includes('/auth/me')) {
      failedRequests.push({ pageUrl: page.url(), url: res.url(), status: res.status() })
    }
  })

  const report = { shots: [], sidebarLinks: [], metrics: {}, smoke: {}, consoleErrors, failedRequests }

  // 1. Login
  await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' })
  await page.waitForSelector('input[name="email"]:not([disabled])', { timeout: 15000 })
  await page.fill('input[name="email"]', EMAIL)
  await page.fill('input[name="password"]', PASSWORD)
  await Promise.all([
    page.waitForURL((u) => !u.pathname.startsWith('/login'), { timeout: 20000 }),
    page.click('[data-testid="auth-submit"]'),
  ])
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(1000)

  // 2. Workspace home + sidebar
  const sidebarLinks = await page.evaluate(() => {
    const group = document.querySelector('.sidebarResourcesGroup')
    if (!group) return []
    return Array.from(group.querySelectorAll('a, button')).map((el) => ({
      tag: el.tagName.toLowerCase(),
      text: el.textContent?.trim() || '',
      href: el.getAttribute('href') || null,
      title: el.getAttribute('title') || null,
    }))
  })
  report.sidebarLinks = sidebarLinks
  const homeShot = shotPath('01-workspace-home')
  await page.screenshot({ path: homeShot, fullPage: true })
  report.shots.push(homeShot)

  // Also capture zoomed sidebar crop if sidebar exists
  const sidebarEl = page.locator('.simSidebar, aside').first()
  if (await sidebarEl.count()) {
    const sidebarShot = shotPath('01b-workspace-sidebar')
    await sidebarEl.screenshot({ path: sidebarShot })
    report.shots.push(sidebarShot)
  }

  // Test clicking sidebar links if present
  const hasTriggersLink = sidebarLinks.some((l) => l.href === '/triggers')
  const hasDirectoryLink = sidebarLinks.some((l) => l.href === '/directory')
  report.smoke.sidebarHasTriggers = hasTriggersLink
  report.smoke.sidebarHasDirectory = hasDirectoryLink

  if (hasTriggersLink) {
    await page.click('.sidebarResourcesGroup a[href="/triggers"]')
    await page.waitForURL('**/triggers', { timeout: 10000 })
    report.smoke.sidebarNavTriggers = page.url().endsWith('/triggers')
    await page.goto(`${BASE_URL}/`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(500)
  }
  if (hasDirectoryLink) {
    await page.click('.sidebarResourcesGroup a[href="/directory"]')
    await page.waitForURL('**/directory', { timeout: 10000 })
    report.smoke.sidebarNavDirectory = page.url().endsWith('/directory')
  }

  // 3. Reference /tables
  await page.goto(`${BASE_URL}/tables`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1000)
  report.metrics.tables = await collectMetrics(page)
  const tablesShot = shotPath('02-tables-reference')
  await page.screenshot({ path: tablesShot, fullPage: true })
  report.shots.push(tablesShot)

  // 4. /triggers
  await page.goto(`${BASE_URL}/triggers`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1000)
  report.metrics.triggers = await collectMetrics(page)
  const triggersShot = shotPath('03-triggers')
  await page.screenshot({ path: triggersShot, fullPage: true })
  report.shots.push(triggersShot)

  // Functional smoke on /triggers
  const triggerSelects = page.locator('.triggersCreateCard select')
  const triggerTypeSelect = triggerSelects.nth(0)
  await triggerTypeSelect.selectOption('event')
  const eventSelectCount = await page.locator('.triggersCreateCard select').count()
  const eventSelectVisible = await page.locator('.triggersCreateCard select').nth(1).isVisible().catch(() => false)
  await triggerTypeSelect.selectOption('webhook')
  const webhookCronRowHidden = (await page.locator('.triggersCreateCard select').count()) === 1
  await triggerTypeSelect.selectOption('cron')
  const scheduleSelect = page.locator('.triggersCreateCard select').nth(2)
  await scheduleSelect.selectOption('weekly')
  const weekdayChips = await page.locator('.triggersWeekdayChips label').count()
  const weekdayChipsChecked = await page.locator('.triggersWeekdayChips label.checked').count()
  // toggle Saturday chip
  await page.locator('.triggersWeekdayChips label').nth(6).click()
  const weekdayAfterToggle = await page.locator('.triggersWeekdayChips label.checked').count()
  await page.locator('.triggersWeekdayChips label').nth(6).click()
  const triggersWeeklyShot = shotPath('03b-triggers-weekly-form')
  await page.screenshot({ path: triggersWeeklyShot, fullPage: true })
  report.shots.push(triggersWeeklyShot)
  await scheduleSelect.selectOption('daily')

  // Refresh button clickable
  await page.click('.triggersHeaderActions button')
  await page.waitForTimeout(500)

  // Check list items and open history if any exist
  const triggerCardsCount = await page.locator('.triggersCard').count()
  let historyOpened = false
  if (triggerCardsCount > 0) {
    await page.locator('.triggersCard').first().locator('button', { hasText: '运行历史' }).click()
    await page.waitForTimeout(600)
    historyOpened = await page.locator('.triggersHistory').isVisible().catch(() => false)
    if (historyOpened) {
      const histShot = shotPath('03c-triggers-history-modal')
      await page.screenshot({ path: histShot, fullPage: true })
      report.shots.push(histShot)
      await page.locator('.triggersHistory button', { hasText: '关闭' }).click()
      await page.waitForTimeout(200)
    }
  }
  report.smoke.triggers = {
    triggerCardsCount,
    eventSelectCount,
    eventSelectVisible,
    webhookCronRowHidden,
    weekdayChips,
    weekdayChipsChecked,
    weekdayAfterToggle,
    historyOpened,
    createBtnDisabledWhenEmpty: await page.locator('.triggersCreateCard button.triggersButtonPrimary').isDisabled(),
    createBtnWidth: await page.locator('.triggersCreateCard button.triggersButtonPrimary').evaluate((el) => Math.round(el.getBoundingClientRect().width)),
  }

  // 5. /directory
  await page.goto(`${BASE_URL}/directory`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1000)
  report.metrics.directory = await collectMetrics(page)
  const dirShot = shotPath('04-directory')
  await page.screenshot({ path: dirShot, fullPage: true })
  report.shots.push(dirShot)

  // Functional smoke on /directory
  const dirRowsCount = await page.locator('.dirRow').count()
  const newTopBtn = page.locator('button', { hasText: '新建顶级分组' })
  const newTopBtnVisible = await newTopBtn.isVisible().catch(() => false)
  let createModalVisible = false
  let modalHasCloseBtn = false
  if (newTopBtnVisible) {
    await newTopBtn.click()
    await page.waitForTimeout(300)
    createModalVisible = await page.locator('.dirForm').isVisible().catch(() => false)
    if (createModalVisible) {
      const dirModalShot = shotPath('04b-directory-create-modal')
      await page.screenshot({ path: dirModalShot, fullPage: true })
      report.shots.push(dirModalShot)
      modalHasCloseBtn = await page.locator('.dirForm .dirIconButton').isVisible().catch(() => false)
      await page.keyboard.press('Escape')
      await page.locator('.dirForm .dirIconButton').click()
      await page.waitForTimeout(200)
    }
  }
  // binding input accepts text and enables save button
  const bindingInput = page.locator('.dirBindingRow input')
  await bindingInput.fill('edu-demo')
  const saveBindingEnabled = await page.locator('.dirBindingRow button').isEnabled()
  await bindingInput.fill('')
  report.smoke.directory = {
    dirRowsCount,
    newTopBtnVisible,
    createModalVisible,
    modalHasCloseBtn,
    bindingValue: await bindingInput.inputValue().catch(() => ''),
    saveBindingEnabledAfterTyping: saveBindingEnabled,
    refreshDisabledWhenUnbound: await page.locator('.dirHeaderActions button').isDisabled(),
    emptyStateText: await page.locator('.dirEmpty').first().textContent().catch(() => ''),
  }

  // 6. Also check narrow viewport (768px) for overflow on /triggers and /directory
  await page.setViewportSize({ width: 768, height: 900 })
  await page.goto(`${BASE_URL}/triggers`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(500)
  report.metrics.triggersMobileOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  )
  await page.goto(`${BASE_URL}/directory`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(500)
  report.metrics.directoryMobileOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  )

  await browser.close()
  console.log(JSON.stringify(report, null, 2))
}

run().catch((err) => {
  console.error(err)
  process.exit(1)
})
