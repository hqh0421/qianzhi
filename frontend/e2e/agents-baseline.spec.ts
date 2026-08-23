import { expect, test, type Page, type Route } from '@playwright/test'

const user = { id: 'agent-user-1', name: 'Agent Baseline', email: 'agent@example.test' }
const workspace = { id: 'agent-workspace-1', name: '智能体工作区', role: 'owner' }

const builtinAgents = [{
  id: 'workflow-agent',
  displayName: '工作流专家',
  description: '分析并编排工作流。',
  category: '自动化',
  iconKey: 'workflow',
  sourceType: 'system',
  kind: 'subagent',
  status: 'published',
  runtimeMode: 'react',
  executionStrategy: 'auto',
  invocationModes: ['super_agent'],
  toolNames: ['workflow_read', 'workflow_run'],
  maxSteps: 8,
  maxParallelTools: 2,
  canRunStandalone: false,
  canDelegate: true,
}]

const draftAgent = {
  id: 'draft-agent-1', workspaceId: workspace.id, name: '草稿助手', description: '用于验证草稿链路。', category: '测试',
  status: 'draft', schemaVersion: '1', revision: 2,
  draftSpec: {
    instructions: '保持准确', toolNames: ['file_read'], workflowRefs: ['wf-1'], maxSteps: 6,
    executionStrategy: 'auto',
  },
  publishedSnapshot: {}, disabledReason: '', createdAt: '2026-08-19T00:00:00Z', updatedAt: '2026-08-19T00:00:00Z',
}

const publishedAgent = {
  ...draftAgent,
  id: 'published-agent-1', name: '发布助手', description: '用于验证发布运行链路。', status: 'published', revision: 5,
}

const disabledAgent = {
  ...draftAgent,
  id: 'disabled-agent-1', name: '停用助手', description: '用于验证恢复链路。', status: 'disabled', revision: 3, disabledReason: 'baseline',
}

type CapturedRequest = { path: string; body: unknown }

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({ status, contentType: 'application/json; charset=utf-8', body: JSON.stringify(body) })
}

async function installAgentApi(page: Page, requests: CapturedRequest[]) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname.replace('/api/v1', '')
    const method = request.method()

    if (path === '/auth/me') return json(route, user)
    if (path === '/auth/workspaces') return json(route, [workspace])
    if (path === '/agents/registry/builtin-subagents') return json(route, builtinAgents)
    if (path === '/agents/registry/workspace-agents' && method === 'GET') {
      return json(route, [draftAgent, publishedAgent, disabledAgent])
    }
    if (path === '/agents/registry/workspace-agent-bindings') {
      return json(route, [{ id: 'binding-1', workspaceId: workspace.id, agentId: publishedAgent.id, revision: 5, enabled: false, createdAt: '', updatedAt: '' }])
    }

    if (method === 'POST') requests.push({ path, body: request.postDataJSON() })

    if (path === '/agents/registry/workspace-agents/generate') {
      return json(route, {
        schemaVersion: '1', name: '生成助手', description: '根据需求生成的草稿', category: '企业办公',
        instructions: '先分析再输出', toolNames: ['web_search', 'file_read'], workflowRefs: ['wf-generated'],
        maxSteps: 9, runtimeMode: 'react', executionStrategy: 'auto',
      })
    }
    if (path === '/agents/registry/workspace-agents' && method === 'POST') {
      return json(route, { ...draftAgent, id: 'generated-agent-1', name: '生成助手', description: '根据需求生成的草稿' })
    }
    if (path.endsWith('/publish')) return json(route, { ...draftAgent, status: 'published', revision: 3 })
    if (path.endsWith('/disable')) return json(route, { ...publishedAgent, status: 'disabled', disabledReason: '' })
    if (path.endsWith('/restore')) return json(route, { ...disabledAgent, status: 'draft', disabledReason: '' })
    if (path.endsWith('/binding')) {
      return json(route, { id: 'binding-updated', workspaceId: workspace.id, agentId: publishedAgent.id, revision: 5, enabled: true, createdAt: '', updatedAt: '' })
    }
    if (path.endsWith('/trial-run')) {
      const approval = requests.filter((item) => item.path.endsWith('/trial-run')).length > 1
      return json(route, approval ? {
        agentId: draftAgent.id, revision: 2, conversationId: 'conversation-1', content: '审批后完成', status: 'succeeded',
        toolCalls: [], errors: [], approvalRequests: [], resumeSnapshot: null,
      } : {
        agentId: draftAgent.id, revision: 2, conversationId: 'conversation-1', content: '', status: 'approval_required',
        toolCalls: [], errors: [], approvalRequests: [{ toolCallKey: 'tool-call-1' }], resumeSnapshot: { cursor: 1 },
      })
    }
    if (path.endsWith('/run')) {
      return json(route, {
        agentId: publishedAgent.id, revision: 5, conversationId: 'conversation-2', content: '发布运行完成', status: 'succeeded',
        toolCalls: [], errors: [], approvalRequests: [], resumeSnapshot: null,
      })
    }

    return json(route, {})
  })
}

test.describe('FR-070-03 agents baseline', () => {
  test.use({ viewport: { width: 1440, height: 900 } })

  test.beforeEach(async ({ context, page }) => {
    await context.addCookies([{
      name: 'qianzhi_access_token', value: 'agents-baseline-session', domain: 'localhost', path: '/',
    }, {
      name: 'qianzhi_csrf_token', value: 'agents-baseline-csrf', domain: 'localhost', path: '/',
    }])
    await page.addInitScript((workspaceId) => localStorage.setItem('qianzhi_workspace_id', workspaceId), workspace.id)
  })

  test('keeps the agents page visual baseline', async ({ page }) => {
    await installAgentApi(page, [])
    await page.goto('/agents')
    await expect(page.getByRole('heading', { name: '系统内置子智能体' })).toBeVisible()
    await expect(page.getByText('工作流专家')).toBeVisible()
    await expect(page.getByText('草稿助手')).toBeVisible()
    await expect(page).toHaveScreenshot('agents-page.png', { animations: 'disabled', fullPage: true })
  })

  test('keeps builtin and scenario search filtering', async ({ page }) => {
    await installAgentApi(page, [])
    await page.goto('/agents')
    const search = page.getByPlaceholder('搜索系统智能体或行业场景...')
    await search.fill('工作流')
    await expect(page.getByText('工作流专家')).toBeVisible()
    await expect(page.getByText('教育', { exact: true })).toHaveCount(0)
    await search.fill('教育')
    await expect(page.getByText('工作流专家')).toHaveCount(0)
    await expect(page.getByRole('heading', { name: '教育' })).toBeVisible()
  })

  test('keeps generated draft history and save payload', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installAgentApi(page, requests)
    await page.goto('/agents')
    await page.getByRole('button', { name: '新建智能体' }).click()
    await page.getByPlaceholder(/描述你希望智能体完成的任务/).fill('创建一个企业办公助手')
    await page.getByRole('button', { name: '超级智能体生成草稿' }).click()
    await expect(page.getByText('已进行 1 轮生成')).toBeVisible()
    await expect(page.locator('.agentDraftForm input').first()).toHaveValue('生成助手')
    await page.getByRole('button', { name: '保存草稿' }).click()

    expect(requests.filter((item) => item.path.endsWith('/generate'))).toEqual([{
      path: '/agents/registry/workspace-agents/generate',
      body: { requirement: '创建一个企业办公助手', requirementHistory: [] },
    }])
    expect(requests.find((item) => item.path === '/agents/registry/workspace-agents')).toEqual({
      path: '/agents/registry/workspace-agents',
      body: {
        name: '生成助手', description: '根据需求生成的草稿', category: '企业办公', instructions: '先分析再输出',
        toolNames: ['web_search', 'file_read'], workflowRefs: ['wf-generated'], maxSteps: 9,
        executionStrategy: 'auto',
      },
    })
    await expect(page.getByText('生成助手')).toBeVisible()
  })

  test('keeps publish, disable, restore and binding contracts', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installAgentApi(page, requests)
    await page.goto('/agents')

    await page.locator('.builtinAgentCard').filter({ hasText: '草稿助手' }).getByRole('button', { name: '发布' }).click()
    await page.locator('.builtinAgentCard').filter({ hasText: '发布助手' }).getByRole('button', { name: '加入超级智能体' }).click()
    await page.locator('.builtinAgentCard').filter({ hasText: '发布助手' }).getByRole('button', { name: '停用' }).click()
    await page.locator('.builtinAgentCard').filter({ hasText: '停用助手' }).getByRole('button', { name: '恢复草稿' }).click()

    expect(requests).toEqual(expect.arrayContaining([
      { path: '/agents/registry/workspace-agents/draft-agent-1/publish', body: {} },
      { path: '/agents/registry/workspace-agents/published-agent-1/disable', body: { reason: '' } },
      { path: '/agents/registry/workspace-agents/disabled-agent-1/restore', body: {} },
      { path: '/agents/registry/workspace-agents/published-agent-1/binding', body: { enabled: true } },
    ]))
  })

  test('keeps trial, approval resume and published run payloads', async ({ page }) => {
    const requests: CapturedRequest[] = []
    await installAgentApi(page, requests)
    await page.goto('/agents')

    await page.locator('.builtinAgentCard').filter({ hasText: '草稿助手' }).getByRole('button', { name: '试运行' }).click()
    await page.getByPlaceholder('输入测试消息……').fill('验证草稿')
    await page.locator('.workspaceAgentComposer').getByRole('button', { name: '发送' }).click()
    await page.getByRole('button', { name: '批准并继续' }).click()
    await expect(page.getByText('审批后完成')).toBeVisible()
    await page.getByRole('button', { name: '关闭' }).click()

    await page.locator('.builtinAgentCard').filter({ hasText: '发布助手' }).getByRole('button', { name: '对话测试' }).click()
    await page.getByPlaceholder('输入测试消息……').fill('验证发布')
    await page.locator('.workspaceAgentComposer').getByRole('button', { name: '发送' }).click()
    await expect(page.getByText('发布运行完成')).toBeVisible()

    const trialRequests = requests.filter((item) => item.path.endsWith('/trial-run'))
    expect(trialRequests).toEqual([{
      path: '/agents/registry/workspace-agents/draft-agent-1/trial-run',
      body: { prompt: '验证草稿', approvedToolCallKeys: [] },
    }, {
      path: '/agents/registry/workspace-agents/draft-agent-1/trial-run',
      body: {
        prompt: '验证草稿', conversationId: 'conversation-1', approvedToolCallKeys: ['tool-call-1'], resumeSnapshot: { cursor: 1 },
      },
    }])
    expect(requests.find((item) => item.path.endsWith('/published-agent-1/run'))).toEqual({
      path: '/agents/registry/workspace-agents/published-agent-1/run',
      body: { prompt: '验证发布', approvedToolCallKeys: [] },
    })
  })
})
