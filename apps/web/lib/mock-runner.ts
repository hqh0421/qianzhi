import type { Agent, AgentInput, AgentRun } from './agents'

const sectionByAgent = {
  'xhs-copywriter': ['爆款角度', '可发布文案', '标签建议', '转化提醒'],
  'meeting-notes': ['会议结论', '待办事项', '风险提醒', '下一步'],
  'resume-polish': ['优化版本', '量化建议', '关键词补齐', '面试追问'],
  'local-review': ['点评正文', '亮点提炼', '适合人群', '发布建议'],
  'mood-companion': ['情绪回应', '事实拆分', '今晚小行动', '边界提醒']
} as const

export function runMockAgent(agent: Agent, input: AgentInput, model = 'mock-deepseek-chat'): AgentRun {
  const sections = sectionByAgent[agent.id]
  const goal = input.goal.trim()
  const context = input.context?.trim() || '暂无补充信息'
  const tone = input.tone || agent.fields.toneOptions[0]
  const createdAt = new Date().toISOString()
  const durationMs = 920 + Math.floor(Math.random() * 1200)
  const tokens = Math.max(680, Math.min(2200, Math.floor((goal.length + context.length) * 7.5)))

  const output = [
    `已按「${tone}」风格处理：${goal}`,
    '',
    `## ${sections[0]}`,
    buildPrimarySection(agent.id, goal, context),
    '',
    `## ${sections[1]}`,
    buildDeliverable(agent.id, goal, context, tone),
    '',
    `## ${sections[2]}`,
    buildChecklist(agent.id),
    '',
    `## ${sections[3]}`,
    buildControlNote(agent.id)
  ].join('\n')

  return {
    id: `run_${Date.now()}`,
    agentId: agent.id,
    agentName: agent.name,
    input,
    output,
    status: 'succeeded',
    model,
    tokens,
    costCents: Math.max(1, Math.round(tokens * 0.002)),
    durationMs,
    createdAt
  }
}

function buildPrimarySection(agentId: Agent['id'], goal: string, context: string) {
  switch (agentId) {
    case 'xhs-copywriter':
      return `- 核心卖点：${context}\n- 内容切入：从真实体验、具体场景和可复制收益切入。\n- 用户动作：收藏、私信、到店或下单。`
    case 'meeting-notes':
      return `- 本次会议围绕「${goal}」展开。\n- 已识别关键信息：${context}\n- 建议把结论和待办拆开，便于会后追踪。`
    case 'resume-polish':
      return `- 目标岗位：${goal}\n- 原经历需要补充动作、方法、结果三个要素。\n- 优先加入数字、规模、工具和业务影响。`
    case 'local-review':
      return `- 推荐角度：真实体验 + 细节记忆点。\n- 可突出信息：${context}\n- 避免写成广告，保留一点个人感受。`
    case 'mood-companion':
      return `- 你现在需要的不是立刻证明自己没问题，而是先把事件和感受分开。\n- 事件线索：${context}\n- 可以先做一个低成本的小恢复动作。`
  }
}

function buildDeliverable(agentId: Agent['id'], goal: string, context: string, tone: string) {
  switch (agentId) {
    case 'xhs-copywriter':
      return `1. 今天发现一个很适合收藏的选择：${goal}。\n2. 最打动我的点是：${context}。\n3. 如果你也在找类似体验，可以先收藏，周末直接照着去。\n\n标题备选：\n- 这家真的适合想安静待一下午的人\n- 不是网红店，但体验很稳\n- ${tone}版种草：我会二刷的理由`
    case 'meeting-notes':
      return `结论：会议已围绕「${goal}」形成初步共识。\n\n待办：\n- 明确负责人和截止时间。\n- 把争议点单独拉表。\n- 下次会议只追踪未关闭事项。\n\n原始依据：${context}`
    case 'resume-polish':
      return `优化表达：围绕「${goal}」岗位要求，负责相关项目的信息整理、内容执行与结果复盘，通过明确目标、拆解流程和持续优化，使项目产出更稳定。\n\n建议补数字：处理量、转化率、增长幅度、协作人数、周期。`
    case 'local-review':
      return `这家店给我的感觉不是那种用力营销的店，而是细节还挺稳。${context}。如果你刚好在附近，想找一个不踩雷的选择，可以把它放进备选。`
    case 'mood-companion':
      return `先抱抱你。遇到「${goal}」这种情况，不舒服是正常反应。\n\n你可以今晚只做三件小事：\n1. 先喝水或洗个热水澡。\n2. 写下让你最难受的一句话。\n3. 明天只处理一个最小动作，不急着解决全部问题。`
  }
}

function buildChecklist(agentId: Agent['id']) {
  switch (agentId) {
    case 'xhs-copywriter':
      return '- 补一张真实场景图。\n- 标题不要超过22字。\n- 标签控制在6-8个。\n- 评论区预留一个互动问题。'
    case 'meeting-notes':
      return '- 每个待办要有负责人。\n- 没有截止时间的任务默认不可追踪。\n- 风险项需要单独同步。'
    case 'resume-polish':
      return '- 加入量化结果。\n- 删除空泛形容词。\n- 对齐目标岗位关键词。'
    case 'local-review':
      return '- 保留真实缺点更可信。\n- 多写细节，少写口号。\n- 适合搭配图片发布。'
    case 'mood-companion':
      return '- 如果情绪持续严重影响睡眠或生活，建议找专业支持。\n- 不要在情绪高峰做重大决定。\n- 先照顾身体状态。'
  }
}

function buildControlNote(agentId: Agent['id']) {
  const common = '本次为MVP模拟输出，已记录模型、耗时、token和成本，后续可替换为真实模型Provider。'
  if (agentId === 'mood-companion') {
    return `${common}\n情绪类Agent只提供支持性表达，不替代心理咨询、医疗诊断或危机干预。`
  }
  return common
}
