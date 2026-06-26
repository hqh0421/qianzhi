/**
 * Block 注册表。
 * 默认节点来自 doc/tech/NODE_ELEMENTS.md，并参考 Sim/Dify/n8n 的节点分层。
 */

import type { BlockConfig } from './types'

const blocks: Record<string, BlockConfig> = {
  start: {
    type: 'start',
    name: '开始',
    description: '工作流入口，定义用户输入变量',
    icon: 'play',
    color: '#4CAF50',
    category: 'trigger',
    priority: 'P0',
    subBlocks: [
      {
        id: 'variables',
        title: '输入变量',
        type: 'variables',
        value: [{ id: 'query', type: 'paragraph', label: '用户输入', required: true }],
        helper: '定义工作流启动时需要用户填写的输入变量。',
      },
    ],
    inputs: [],
    outputs: [{ id: 'output', title: '输出' }],
  },
  end: {
    type: 'end',
    name: '结束',
    description: '工作流出口，定义最终输出',
    icon: 'flag',
    color: '#9E9E9E',
    category: 'logic',
    priority: 'P0',
    subBlocks: [
      { id: 'outputs', title: '输出变量', type: 'end-outputs', value: [{ variable: 'result', value: '{{start.output}}' }], required: true, helper: '定义最终返回字段。每一项包含字段名和变量引用，例如 {{llm.output}}。' },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [],
  },
  llm: {
    type: 'llm',
    name: 'LLM',
    description: '调用大语言模型生成文本',
    icon: 'brain',
    color: '#6366f1',
    category: 'ai',
    priority: 'P0',
    subBlocks: [
      {
        id: 'systemPrompt',
        title: '系统提示词',
        type: 'textarea',
        rows: 6,
        required: true,
        value: '你是一个可靠的工作流 LLM 节点。',
        helper: '设置模型的角色、任务要求和输出格式。运行时会自动附带用户输入和上游节点输出。',
      },
      {
        id: 'useUpstreamInput',
        title: '使用上游输入',
        type: 'switch',
        value: true,
        helper: '关闭后，即使节点有连线，也不会把上游输出作为当前节点输入。',
      },
      {
        id: 'model',
        title: '模型',
        type: 'model-select',
        value: '',
        placeholder: '留空使用全局模型配置',
      },
      { id: 'contextEnabled', title: '启用上下文', type: 'switch', value: false, helper: '开启后会把指定变量作为额外上下文传给模型。' },
      {
        id: 'contextVariable',
        title: '上下文变量',
        type: 'variable',
        placeholder: '{{knowledge.documents}}',
        condition: { field: 'contextEnabled', value: 'true' },
      },
      { id: 'visionEnabled', title: '启用视觉', type: 'switch', value: false },
      {
        id: 'visionVariable',
        title: '视觉输入变量',
        type: 'variable',
        placeholder: '{{start.files}}',
        condition: { field: 'visionEnabled', value: 'true' },
      },
      { id: 'structuredOutputEnabled', title: '结构化输出', type: 'switch', value: false },
      {
        id: 'responseFormat',
        title: '输出 Schema',
        type: 'code',
        rows: 8,
        placeholder: '{\n  "type": "object",\n  "properties": {\n    "result": { "type": "string" }\n  },\n  "required": ["result"]\n}',
        condition: { field: 'structuredOutputEnabled', value: 'true' },
        helper: '按当前 schema 格式保存 JSON Schema；后续 Agent 编辑工作流可直接改这个字段。',
      },
      { id: 'temperature', title: 'Temperature', type: 'number', value: 0.7 },
      { id: 'maxTokens', title: 'Max Output Tokens', type: 'number', value: 4096 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  agent: {
    type: 'agent',
    name: 'Agent',
    description: '自主规划并调用工具完成任务',
    icon: 'bot',
    color: '#8B5CF6',
    category: 'ai',
    priority: 'P0',
    subBlocks: [
      { id: 'instruction', title: 'Agent 指令', type: 'textarea', placeholder: '描述 Agent 的角色、目标和约束', rows: 5, required: true },
      { id: 'tools', title: '可用工具', type: 'textarea', placeholder: 'search, database, http...', rows: 3 },
      { id: 'maxSteps', title: '最大步数', type: 'number', value: 5 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  condition: {
    type: 'condition',
    name: '条件分支',
    description: '根据条件表达式分流执行',
    icon: 'git-branch',
    color: '#F59E0B',
    category: 'logic',
    priority: 'P0',
    subBlocks: [
      { id: 'condition', title: '条件表达式', type: 'input', placeholder: '例如：{{score}} > 80', required: true },
      { id: 'logicalOperator', title: '逻辑关系', type: 'select', value: 'AND', options: [{ label: 'AND', value: 'AND' }, { label: 'OR', value: 'OR' }] },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'true', title: 'True' }, { id: 'false', title: 'False' }],
  },
  code: {
    type: 'code',
    name: '代码执行',
    description: '执行 JavaScript/Python 代码',
    icon: 'code',
    color: '#10B981',
    category: 'core',
    priority: 'P0',
    subBlocks: [
      { id: 'code', title: 'Code', type: 'code', placeholder: 'return { result: input }', rows: 10, required: true },
      { id: 'useUpstreamInput', title: '使用上游输入', type: 'switch', value: true, helper: '关闭后，即使节点有连线，也不会把上游输出作为当前节点输入。' },
      { id: 'language', title: 'Language', type: 'dropdown', value: 'javascript', options: [{ label: 'JavaScript', value: 'javascript' }, { label: 'Python', value: 'python' }] },
      { id: 'timeoutSeconds', title: 'Timeout Seconds', type: 'number', value: 30, helper: '节点执行超时时间，超过后工作流会标记该节点失败。' },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  api: {
    type: 'api',
    name: 'HTTP 请求',
    description: '发送 HTTP 请求到外部 API',
    icon: 'globe',
    color: '#EC4899',
    category: 'integration',
    priority: 'P0',
    subBlocks: [
      { id: 'method', title: '方法', type: 'select', value: 'GET', options: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map((value) => ({ label: value, value })) },
      { id: 'url', title: 'URL', type: 'input', placeholder: 'https://api.example.com/data', required: true },
      { id: 'headers', title: 'Headers JSON', type: 'textarea', placeholder: '{"Content-Type":"application/json"}', rows: 3 },
      { id: 'body', title: 'Body', type: 'textarea', placeholder: '{{prev.output}}', rows: 4 },
      { id: 'useInput', title: '使用输入内容', type: 'switch', value: true },
      { id: 'cookies', title: 'Cookies JSON', type: 'textarea', placeholder: '{"session":"abc123"}', rows: 2 },
      { id: 'authentication', title: '认证方式', type: 'select', value: 'none', options: [{ label: '无', value: 'none' }, { label: 'Basic Auth', value: 'basic' }, { label: 'Bearer Token', value: 'bearer' }, { label: 'API Key', value: 'api_key' }] },
      { id: 'authUsername', title: '用户名', type: 'input', placeholder: '仅 Basic Auth 需要' },
      { id: 'authPassword', title: '密码 / Token', type: 'input', placeholder: 'Basic Auth 密码或 Bearer Token' },
      { id: 'saveTo', title: '保存变量', type: 'input', placeholder: '可选，保存响应到变量名' },
      { id: 'output', title: '输出内容', type: 'select', value: 'fullResponse', options: [{ label: '完整响应', value: 'fullResponse' }, { label: '选中数据', value: 'selectedData' }, { label: '无', value: 'none' }] },
      { id: 'timeout', title: '超时秒数', type: 'number', value: 30 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }, { id: 'status', title: '状态码' }],
  },
  webhook: {
    type: 'webhook',
    name: 'Webhook',
    description: 'HTTP 触发入口',
    icon: 'webhook',
    color: '#3B82F6',
    category: 'trigger',
    priority: 'P0',
    subBlocks: [
      { id: 'path', title: '路径', type: 'input', placeholder: '/webhook/customer-created' },
      { id: 'method', title: '方法', type: 'select', value: 'POST', options: [{ label: 'POST', value: 'POST' }, { label: 'GET', value: 'GET' }] },
    ],
    inputs: [],
    outputs: [{ id: 'output', title: '输出' }],
  },
  template: {
    type: 'template',
    name: '文本处理',
    description: '模板渲染、文本拼接和格式化',
    icon: 'text',
    color: '#06B6D4',
    category: 'core',
    priority: 'P0',
    subBlocks: [
      { id: 'template', title: '文本模板', type: 'textarea', placeholder: '客户：{{customer.name}}\\n需求：{{query}}', rows: 5, required: true },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  variable: {
    type: 'variable',
    name: '变量赋值',
    description: '设置或更新变量值',
    icon: 'variable',
    color: '#F97316',
    category: 'core',
    priority: 'P0',
    subBlocks: [
      { id: 'name', title: '变量名', type: 'input', placeholder: 'score' },
      { id: 'value', title: '变量值', type: 'textarea', placeholder: '{{llm.output}}', rows: 3 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  loop: {
    type: 'loop',
    name: '循环',
    description: '遍历列表逐项处理',
    icon: 'repeat',
    color: '#A855F7',
    category: 'logic',
    priority: 'P0',
    subBlocks: [
      { id: 'listVariable', title: '列表变量', type: 'input', placeholder: '{{items}}' },
      { id: 'iterationLimit', title: '迭代上限', type: 'number', value: 100 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'item', title: 'Item' }, { id: 'done', title: 'Done' }],
  },
  iteration: {
    type: 'iteration',
    name: '迭代',
    description: '循环体内部执行节点',
    icon: 'iteration',
    color: '#7C3AED',
    category: 'logic',
    priority: 'P0',
    subBlocks: [
      { id: 'itemVariable', title: '当前项变量', type: 'input', value: 'item' },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  classifier: simpleBlock('classifier', '分类器', '根据输入内容自动分类路由', 'classifier', '#14B8A6', 'ai', 'P1', ['input'], ['class', 'reason']),
  parallel: simpleBlock('parallel', '并行', '多分支并行执行后汇合', 'parallel', '#64748B', 'logic', 'P1', ['input'], ['branchA', 'branchB', 'done']),
  'var-agg': simpleBlock('var-agg', '变量聚合', '收集多个分支输出并合并', 'merge', '#D97706', 'core', 'P1', ['input'], ['output']),
  'param-extract': simpleBlock('param-extract', '参数提取', '从文本中提取结构化参数', 'extract', '#0891B2', 'ai', 'P1', ['input'], ['params']),
  error: simpleBlock('error', '错误处理', '捕获上游错误并执行降级逻辑', 'error', '#EF4444', 'logic', 'P1', ['input'], ['output']),
  tool: simpleBlock('tool', '工具调用', '调用注册工具，如搜索、数据库或 MCP 工具', 'tool', '#7C3AED', 'integration', 'P1', ['input'], ['output']),
  slack: notifyBlock('slack', 'Slack 通知', '发送 Slack 消息', '#4A154B', 'P1'),
  gmail: notifyBlock('gmail', '邮件', '发送邮件', '#EA4335', 'P1'),
  wecom: notifyBlock('wecom', '企业微信', '发送企业微信消息', '#07C160', 'P1'),
  datetime: {
    type: 'datetime',
    name: '日期时间',
    description: '获取或格式化当前时间',
    icon: 'clock',
    color: '#6366F1',
    category: 'core',
    priority: 'P1',
    subBlocks: [
      {
        id: 'format',
        title: '日期格式',
        type: 'select',
        value: '%Y-%m-%d %H:%M:%S',
        options: [
          { label: '2026-06-15 14:30:00', value: '%Y-%m-%d %H:%M:%S' },
          { label: '2026-06-15', value: '%Y-%m-%d' },
          { label: '2026/06/15', value: '%Y/%m/%d' },
          { label: '14:30:00', value: '%H:%M:%S' },
          { label: '2026-06-15T14:30:00', value: '%Y-%m-%dT%H:%M:%S' },
          { label: '20260615', value: '%Y%m%d' },
          { label: 'Jun 15, 2026', value: '%b %d, %Y' },
          { label: '自定义', value: 'custom' },
        ],
      },
      {
        id: 'customFormat',
        title: '自定义格式',
        type: 'input',
        placeholder: '例如：%Y年%m月%d日 %H:%M',
        condition: { field: 'format', value: 'custom' },
      },
      {
        id: 'timezone',
        title: '时区',
        type: 'select',
        value: 'beijing',
        options: [
          { label: 'UTC', value: 'utc' },
          { label: '北京时间 (UTC+8)', value: 'beijing' },
          { label: '东京时间 (UTC+9)', value: 'tokyo' },
          { label: '纽约时间 (UTC-5)', value: 'newyork' },
          { label: '伦敦时间 (UTC+0)', value: 'london' },
        ],
      },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'datetime', title: '日期时间' }, { id: 'timestamp', title: '时间戳' }],
  },
  knowledge: simpleBlock('knowledge', '知识库检索', '从向量库检索相关文档', 'database', '#22C55E', 'ai', 'P2', ['query'], ['documents']),
  subflow: simpleBlock('subflow', '子流程', '调用另一个工作流', 'subflow', '#64748B', 'logic', 'P2', ['input'], ['output']),
  'file-search': simpleBlock('file-search', '文件搜索', '搜索文件库', 'file-search', '#A3E635', 'integration', 'P2', ['query'], ['files']),
  calculator: simpleBlock('calculator', '计算器', '数学表达式计算', 'calculator', '#FBBF24', 'core', 'P2', ['input'], ['result']),
  weather: simpleBlock('weather', '天气查询', '查询天气信息', 'weather', '#38BDF8', 'integration', 'P2', ['input'], ['weather']),
  list: simpleBlock('list', '列表处理', '列表拆分、聚合或过滤', 'list', '#FB923C', 'core', 'P2', ['input'], ['output']),
  json: simpleBlock('json', 'JSON 处理', 'JSON 解析、转换和提取', 'json', '#4ADE80', 'core', 'P2', ['input'], ['output']),
  discord: notifyBlock('discord', 'Discord', '发送 Discord 消息', '#5865F2', 'P2'),
}

function simpleBlock(
  type: string,
  name: string,
  description: string,
  icon: string,
  color: string,
  category: BlockConfig['category'],
  priority: BlockConfig['priority'],
  inputs: string[],
  outputs: string[]
): BlockConfig {
  return {
    type,
    name,
    description,
    icon,
    color,
    category,
    priority,
    subBlocks: [
      { id: 'config', title: '配置项', type: 'json', value: {}, helper: '使用键值对维护该节点的扩展配置。' },
    ],
    inputs: inputs.map((id) => ({ id, title: id })),
    outputs: outputs.map((id) => ({ id, title: id })),
  }
}

function notifyBlock(
  type: string,
  name: string,
  description: string,
  color: string,
  priority: BlockConfig['priority']
): BlockConfig {
  return {
    type,
    name,
    description,
    icon: type,
    color,
    category: 'communication',
    priority,
    subBlocks: [
      { id: 'recipient', title: '接收人/频道', type: 'input', placeholder: 'user@example.com 或群机器人地址' },
      { id: 'message', title: '消息内容', type: 'textarea', placeholder: '{{prev.output}}', rows: 4 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'sent', title: '已发送' }],
  }
}

export function getBlock(type: string): BlockConfig | undefined {
  return blocks[type]
}

export function getAllBlocks(): BlockConfig[] {
  return Object.values(blocks)
}

export function getBlocksByCategory(category: BlockConfig['category']): BlockConfig[] {
  return Object.values(blocks).filter((block) => block.category === category)
}

export function getAllBlockTypes(): string[] {
  return Object.keys(blocks)
}
