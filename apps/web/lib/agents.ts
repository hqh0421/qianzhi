export type AgentPriority = 'P0' | 'P1' | 'P2'

export type AgentId =
  | 'xhs-copywriter'
  | 'meeting-notes'
  | 'resume-polish'
  | 'local-review'
  | 'mood-companion'

export type AgentInput = {
  goal: string
  context?: string
  tone?: string
}

export type AgentRun = {
  id: string
  agentId: AgentId
  agentName: string
  input: AgentInput
  output: string
  status: 'succeeded'
  model: string
  tokens: number
  costCents: number
  durationMs: number
  createdAt: string
}

export type Agent = {
  id: AgentId
  name: string
  priority: AgentPriority
  audience: string
  promise: string
  description: string
  example: string
  tags: string[]
  fields: {
    goalLabel: string
    goalPlaceholder: string
    contextLabel: string
    contextPlaceholder: string
    toneOptions: string[]
  }
}

export const agents: Agent[] = [
  {
    id: 'xhs-copywriter',
    name: '小红书 / 抖音文案助手',
    priority: 'P0',
    audience: '商家 / 博主 / 运营团队',
    promise: '把产品卖点变成可直接发布的种草内容。',
    description: '适合新品宣传、探店、课程推广、私域引流等高频内容场景。',
    example: '为一家杭州咖啡店生成 10 条小红书种草文案，突出安静办公和手冲咖啡。',
    tags: ['内容生成', '种草文案', '商家刚需'],
    fields: {
      goalLabel: '你要推广什么',
      goalPlaceholder: '例如：杭州城西一家适合办公的精品咖啡店',
      contextLabel: '补充卖点',
      contextPlaceholder: '例如：人均 45 元，有窗边座位，手冲豆单每周更新',
      toneOptions: ['真实体验', '轻松活泼', '专业种草', '强转化']
    }
  },
  {
    id: 'meeting-notes',
    name: '会议纪要助手',
    priority: 'P0',
    audience: '企业团队 / 项目负责人',
    promise: '把会议内容整理成结论、待办、负责人和风险。',
    description: '适合周会、客户沟通、项目复盘、MVP 评审等企业协作场景。',
    example: '整理这段会议记录，输出项目结论、待办事项、负责人和截止时间。',
    tags: ['效率工具', '标准输出', '企业高频'],
    fields: {
      goalLabel: '会议目标',
      goalPlaceholder: '例如：整理产品 MVP 评审会议纪要',
      contextLabel: '会议原文或要点',
      contextPlaceholder: '粘贴会议聊天记录、录音转写文本或零散要点',
      toneOptions: ['简洁正式', '项目管理', '老板可读', '行动导向']
    }
  },
  {
    id: 'resume-polish',
    name: '简历优化助手',
    priority: 'P1',
    audience: '求职者 / 学生',
    promise: '把普通经历改成更清晰、更有结果感的简历表达。',
    description: '适合针对岗位 JD 优化项目经历、实习经历和自我介绍。',
    example: '把这段运营实习经历优化成适合新媒体运营岗位的简历描述。',
    tags: ['求职', '表达优化', '转化明确'],
    fields: {
      goalLabel: '目标岗位',
      goalPlaceholder: '例如：新媒体运营、产品经理、前端开发',
      contextLabel: '原始经历',
      contextPlaceholder: '粘贴你的经历、项目、成果数字或岗位 JD',
      toneOptions: ['专业克制', '结果导向', '校招适用', '资深候选人']
    }
  },
  {
    id: 'local-review',
    name: '探店文案助手',
    priority: 'P1',
    audience: '本地生活商家 / 达人',
    promise: '把店铺信息变成自然、不生硬的点评风格内容。',
    description: '适合餐饮、美甲、咖啡、民宿、亲子等本地生活场景。',
    example: '输入店名和特色，生成大众点评风格评价，突出环境和性价比。',
    tags: ['本地生活', '可玩性', '转化'],
    fields: {
      goalLabel: '店铺或地点',
      goalPlaceholder: '例如：一家社区日料小店',
      contextLabel: '体验细节',
      contextPlaceholder: '例如：三文鱼厚切，座位少，老板会推荐隐藏菜单',
      toneOptions: ['真实点评', '朋友安利', '精致生活', '避坑提醒']
    }
  },
  {
    id: 'mood-companion',
    name: '情绪树洞',
    priority: 'P2',
    audience: '个人用户',
    promise: '给用户一个有边界、不过度承诺的情绪回应。',
    description: '适合轻度情绪陪伴和表达整理，不替代心理咨询或医疗建议。',
    example: '今天被老板批评了，帮我整理情绪，并给我一个今晚能做的小行动。',
    tags: ['情绪价值', '留存', '轻陪伴'],
    fields: {
      goalLabel: '你想被怎么回应',
      goalPlaceholder: '例如：安慰我一下，顺便帮我想下下一步怎么做',
      contextLabel: '发生了什么',
      contextPlaceholder: '可以写具体事件，也可以只写几个关键词',
      toneOptions: ['温柔支持', '理性分析', '朋友聊天', '行动建议']
    }
  }
]

export function getAgent(agentId: string) {
  return agents.find((agent) => agent.id === agentId)
}
