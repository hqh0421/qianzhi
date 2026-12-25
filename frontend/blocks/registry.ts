/**
 * Block 注册表。
 * 默认节点来自 docs/tech/NODE_ELEMENTS.md。
 */

import type { BlockConfig, NodeCategory, SubBlockConfig } from './types'

type NodeSchemaSubBlock = Omit<SubBlockConfig, 'value' | 'options'> & {
  defaultValue?: unknown
  options?: Array<string | { label: string; value: string }>
}

type NodeSchemaProjection = Omit<Pick<
  BlockConfig,
  'type' | 'name' | 'description' | 'category' | 'nodeCategory' | 'priority' | 'inputs' | 'outputs' | 'runtimeInputs' | 'flow' | 'subBlocks' | 'handlerAvailable'
>, 'subBlocks'> & { subBlocks: NodeSchemaSubBlock[] }

const blocks: Record<string, BlockConfig> = {
  start: {
    type: 'start',
    name: '开始',
    description: '统一工作流入口，支持对话、手动和 API 触发',
    icon: 'play',
    color: '#4CAF50',
    category: 'trigger',
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [
      {
        id: 'variables',
        title: '输入变量',
        type: 'variables',
        value: [],
        helper: '仅在运行时需要用户补充信息时添加。每个变量会生成独立输出端口，可通过 {{start.变量ID}} 引用。',
      },
    ],
    inputs: [],
    outputs: [],
    triggers: {
      enabled: true,
      available: ['chat', 'manual', 'api'],
    },
  },
  end: {
    type: 'end',
    name: '结束',
    description: '工作流出口，定义最终输出',
    icon: 'flag',
    color: '#9E9E9E',
    category: 'logic',
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [
      { id: 'outputs', title: '输出变量', type: 'end-outputs', value: [{ variable: 'result', value: '{{start.output}}' }], required: true, helper: '定义最终返回字段。节点输出请使用 {{节点ID.输出字段}}，例如 {{llm.output}}；开始节点原始输出可用 {{start.output}}。' },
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
    nodeCategory: 'blocks',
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
        id: 'model',
        title: '模型',
        type: 'model-select',
        value: '',
        placeholder: '留空使用全局模型配置',
      },
      {
        id: 'contextVariable',
        title: '上下文变量',
        type: 'variable',
        placeholder: '{{上游节点.output}}',
        helper: '选择上游节点的输出作为额外上下文传给模型。支持 {{变量}} 引用多个上游节点。',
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
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [
      {
        id: 'agentRef',
        title: '智能体来源',
        type: 'agent-selector',
        value: 'inline',
        required: true,
        helper: '选择系统智能体、已发布用户智能体版本，或使用节点内临时智能体。',
      },
      {
        id: 'messages',
        title: '消息',
        type: 'messages-input',
        value: [{ role: 'user', content: '' }],
        helper: '配置 Agent 的消息模板。支持 system / user / assistant 三种角色，使用 {{变量}} 引用上游输出。',
        condition: { field: 'agentRef', value: 'inline' },
      },
      {
        id: 'model',
        title: '模型',
        type: 'model-select',
        value: '',
        placeholder: '留空使用默认模型',
      },
      {
        id: 'tools',
        title: '可用工具',
        type: 'tool-selector',
        value: [],
        helper: '选择 Agent 在执行过程中可以调用的工具。选中后可展开配置参数。',
        condition: { field: 'agentRef', value: 'inline' },
      },
      {
        id: 'skills',
        title: '技能',
        type: 'skill-selector',
        value: [],
        helper: '选择预定义的技能模板，Agent 可在执行时加载使用。',
      },
      {
        id: 'executionMode',
        title: '执行模式',
        type: 'dropdown',
        value: 'function_calling',
        options: [
          { label: 'Function Calling — 标准工具循环', value: 'function_calling' },
          { label: 'ReAct — 推理+行动循环', value: 'react' },
          { label: 'Plan & Execute — 先规划再执行', value: 'plan_and_execute' },
          { label: 'Single Turn — 单轮对话', value: 'single_turn' },
        ],
        helper: '选择 Agent 的执行策略。Function Calling 适合大多数场景；ReAct 增强可解释性；Plan & Execute 适合复杂多步任务。',
      },
      {
        id: 'maxSteps',
        title: '最大步数',
        type: 'number',
        value: 5,
        helper: 'Agent 最大工具调用步数。',
      },
      {
        id: 'reasoningEffort',
        title: '推理强度',
        type: 'dropdown',
        value: 'medium',
        options: [
          { label: '最低', value: 'minimal' },
          { label: '低', value: 'low' },
          { label: '中', value: 'medium' },
          { label: '高', value: 'high' },
        ],
      },
      {
        id: 'verbosity',
        title: '详细程度',
        type: 'dropdown',
        value: 'medium',
        options: [
          { label: '简洁', value: 'low' },
          { label: '适中', value: 'medium' },
          { label: '详细', value: 'high' },
        ],
      },
      {
        id: 'thinkingLevel',
        title: '思考深度',
        type: 'dropdown',
        value: 'off',
        options: [
          { label: '关闭', value: 'off' },
          { label: '最低', value: 'minimal' },
          { label: '低', value: 'low' },
          { label: '中', value: 'medium' },
          { label: '高', value: 'high' },
          { label: '最高', value: 'max' },
        ],
      },
      {
        id: 'memoryType',
        title: '记忆模式',
        type: 'dropdown',
        value: 'none',
        options: [
          { label: '无', value: 'none' },
          { label: '会话记忆', value: 'conversation' },
          { label: '滑动窗口（消息数）', value: 'sliding_window' },
          { label: '滑动窗口（Token 数）', value: 'sliding_window_tokens' },
        ],
      },
      {
        id: 'conversationId',
        title: '会话 ID',
        type: 'input',
        placeholder: 'workflow:{workflowId}:default',
        condition: { field: 'memoryType', value: ['conversation', 'sliding_window', 'sliding_window_tokens'] },
      },
      {
        id: 'slidingWindowSize',
        title: '窗口大小（消息数）',
        type: 'number',
        placeholder: '例如：20',
        condition: { field: 'memoryType', value: 'sliding_window' },
      },
      {
        id: 'slidingWindowTokens',
        title: '窗口大小（Token 数）',
        type: 'number',
        placeholder: '例如：4000',
        condition: { field: 'memoryType', value: 'sliding_window_tokens' },
      },
      {
        id: 'temperature',
        title: '温度',
        type: 'number',
        value: 0.3,
      },
      {
        id: 'maxTokens',
        title: '最大输出 Token',
        type: 'number',
      },
      {
        id: 'responseFormat',
        title: '输出格式（JSON Schema）',
        type: 'code',
        rows: 6,
        placeholder: '{\n  "type": "object",\n  "properties": {\n    "result": { "type": "string" }\n  }\n}',
        helper: '结构化输出的 JSON Schema，留空则自由输出。',
      },
      {
        id: 'previousInteractionId',
        title: '上一轮交互 ID',
        type: 'input',
        placeholder: '可选：串联上一轮 Agent 交互',
      },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [],
  },
  condition: {
    type: 'condition',
    name: '条件分支',
    description: '按 IF_ELSE 结构配置条件并分流执行。输出条件判断结果、选中路径和选中选项。',
    longDescription:
      '核心工作流节点。根据布尔表达式或结构化条件对工作流进行分支。支持 if/else if/else 多分支。',
    icon: 'git-branch',
    color: '#F59E0B',
    category: 'blocks',
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [
      {
        id: 'ifElseConfig',
        title: '条件配置',
        type: 'condition-builder',
        required: true,
        value: {
          _targetBranches: [{ id: 'true', name: 'IF' }, { id: 'false', name: 'ELSE' }],
          logical_operator: 'and',
          cases: [
            {
              case_id: 'true',
              logical_operator: 'and',
              conditions: [
                {
                  id: 'condition-1',
                  variable_selector: ['start', 'query'],
                  comparison_operator: 'contains',
                  value: '示例',
                },
              ],
            },
          ],
        },
        helper: '配置 IF/ELSE IF/ELSE 条件分支。支持 variable_selector、comparison_operator、and/or 逻辑。',
      },
    ],
    tools: { access: [] },
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'true', title: 'True' }, { id: 'false', title: 'False' }],
  },
  code: {
    type: 'code',
    name: '代码执行',
    description: '执行 JavaScript/Python 代码。无 import 的 JS 本地执行，有 import 或 Python 使用 E2B 沙箱。',
    longDescription:
      '核心工作流节点。在工作流中执行自定义 JavaScript 或 Python 代码。JavaScript 无外部依赖时本地 VM 执行，有 import 或 Python 使用 E2B 安全沙箱。',
    icon: 'code',
    color: '#10B981',
    category: 'blocks',
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [
      { id: 'language', title: '语言', type: 'dropdown', value: 'javascript', options: [{ label: 'JavaScript', value: 'javascript' }, { label: 'Python', value: 'python' }] },
      { id: 'code', title: '代码', type: 'code', placeholder: 'return { result: input }', rows: 10, required: true },
      { id: 'timeoutSeconds', title: '超时时间（秒）', type: 'number', value: 30, helper: '节点执行超时时间，超过后工作流会标记该节点失败。' },
    ],
    tools: { access: [] },
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }, { id: 'stdout', title: 'Stdout' }],
  },
  tool: {
    type: 'tool',
    name: '插件工具动作',
    description: '调用当前成员已授权的第三方应用动作。',
    longDescription: '从已配置的插件连接中选择一个真实动作。插件负责授权和鉴权，工作流无需填写第三方 URL、Token 或 Secret。',
    icon: 'plug',
    color: '#0EA5E9',
    category: 'integration',
    nodeCategory: 'tools',
    priority: 'P0',
    subBlocks: [
      { id: 'tool', title: '插件动作', type: 'integration-tool', placeholder: '选择已授权的插件动作', required: true },
      { id: 'payload', title: '动作参数', type: 'json', value: {}, helper: '字段由所选动作自动生成，可填写固定值或映射上游变量；授权信息由插件连接托管。' },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  api: {
    type: 'api',
    name: 'HTTP 请求',
    description: '连接任意外部 API。支持所有标准 HTTP 方法、自定义 Headers、Query Params、Body。自动包含标准 Headers。',
    longDescription:
      '核心工作流节点。连接任意外部 API，支持所有标准 HTTP 方法和可配置的请求参数。支持 Headers、Query Params、Request Body、认证、重试策略。',
    icon: 'globe',
    color: '#EC4899',
    category: 'blocks',
    nodeCategory: 'tools',
    priority: 'P0',
    subBlocks: [
      { id: 'url', title: 'URL', type: 'input', placeholder: 'https://api.example.com/data', required: true },
      { id: 'method', title: '方法', type: 'select', value: 'GET', options: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map((value) => ({ label: value, value })) },
      { id: 'headers', title: 'Headers', type: 'textarea', placeholder: '{"Content-Type":"application/json"}', rows: 3 },
      { id: 'params', title: 'Query Params', type: 'textarea', placeholder: '{"key":"value"}', rows: 2 },
      { id: 'pathParams', title: 'Path Params', type: 'textarea', placeholder: '{"id":"123"}', rows: 2 },
      { id: 'body', title: 'Body', type: 'textarea', placeholder: '{{llm.output}}', rows: 4 },
      { id: 'formData', title: 'Form Data', type: 'textarea', placeholder: '{"field":"value"}', rows: 3 },
      { id: 'useInput', title: '使用输入内容', type: 'switch', value: true },
      { id: 'cookies', title: 'Cookies', type: 'textarea', placeholder: '{"session":"abc123"}', rows: 2 },
      { id: 'authentication', title: '认证方式', type: 'select', value: 'none', options: [{ label: '无', value: 'none' }, { label: 'Basic Auth', value: 'basic' }, { label: 'Bearer Token', value: 'bearer' }, { label: 'API Key', value: 'api_key' }] },
      { id: 'authUsername', title: '用户名', type: 'input', placeholder: '仅 Basic Auth 需要' },
      { id: 'authPassword', title: '密码 / Token', type: 'input', placeholder: 'Basic Auth 密码或 Bearer Token' },
      { id: 'saveTo', title: '保存变量', type: 'input', placeholder: '可选，保存响应到变量名' },
      { id: 'output', title: '输出内容', type: 'select', value: 'fullResponse', options: [{ label: '完整响应', value: 'fullResponse' }, { label: '选中数据', value: 'selectedData' }, { label: '无', value: 'none' }] },
      { id: 'timeout', title: '超时（毫秒）', type: 'number', value: 300000 },
      { id: 'retries', title: '重试次数', type: 'number', value: 0 },
      { id: 'retryDelayMs', title: '重试延迟（毫秒）', type: 'number', value: 500 },
      { id: 'retryMaxDelayMs', title: '最大重试延迟（毫秒）', type: 'number', value: 30000 },
      { id: 'retryNonIdempotent', title: '重试非幂等方法', type: 'switch', value: false },
    ],
    tools: { access: ['http_request'] },
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }, { id: 'status', title: '状态码' }, { id: 'headers', title: '响应 Headers' }],
  },
  webhook: {
    type: 'webhook',
    name: 'Webhook',
    description: '发布流程应用后生成固定 POST 地址的 HTTP 触发入口',
    icon: 'webhook',
    color: '#3B82F6',
    category: 'trigger',
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [],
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
    nodeCategory: 'blocks',
    priority: 'P0',
    longDescription: '使用沙箱化 Jinja 模板确定性地生成文本。支持 {{ 变量 }}、{% if %} 条件、{% for %} 循环和 upper/join/default 等内置过滤器；变量缺失或语法错误会让节点明确失败。',
    subBlocks: [
      {
        id: 'template',
        title: '文本模板（Jinja）',
        type: 'textarea',
        placeholder: '{% for item in items %}\\n- {{ item.name }}\\n{% endfor %}\\n共 {{ items | length }} 项',
        helper: '可引用运行变量和节点输出，如 {{ start.query }}、{{ llm.output }}；支持循环、条件和过滤器。',
        rows: 8,
        required: true,
      },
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
    nodeCategory: 'blocks',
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
    description: '重复执行内部子图，直到满足退出条件或达到最大次数',
    icon: 'repeat',
    color: '#A855F7',
    category: 'logic',
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [{ id: 'loop', title: '循环配置', type: 'loop-config', required: true }],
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
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [
      { id: 'itemVariable', title: '当前项变量', type: 'input', value: 'item' },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  classifier: {
    type: 'classifier',
    name: '分类器',
    description: '根据输入内容进行意图或类别判断，按分类路由到不同分支',
    icon: 'classifier',
    color: '#0EA5E9',
    category: 'ai',
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [
      { id: 'categories', title: '分类选项', type: 'json', value: [], helper: '声明分类分支，每项 {id, name, keywords?, pattern?}。每个分类生成一个出端口；连线 sourceHandle 使用该 id。' },
      { id: 'prompt', title: '分类提示词', type: 'textarea', placeholder: '请判断用户问题属于哪个分类', rows: 3 },
      { id: 'model', title: '模型', type: 'model-select', placeholder: '留空使用全局模型配置' },
      { id: 'temperature', title: 'Temperature', type: 'number', value: 0.1 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'label', title: '分类' }, { id: 'score', title: '置信度' }],
  },
  router: {
    type: 'router',
    name: '智能路由',
    description: '使用 LLM 分析输入，自动选择最佳分支路径',
    icon: 'git-branch',
    color: '#F59E0B',
    category: 'logic',
    nodeCategory: 'blocks',
    priority: 'P1',
    subBlocks: [
      { id: 'systemPrompt', title: '路由提示词', type: 'textarea', placeholder: '描述每个分支的用途，让模型自动选择', rows: 4, required: true },
      { id: 'routes', title: '路由分支', type: 'json', value: [], helper: '声明分支，每项 {id, name, description}。每个分支生成一个出端口（router-{id}）；留空时退化为直通节点。' },
      { id: 'model', title: '模型', type: 'model-select', placeholder: '留空使用全局模型配置' },
      { id: 'temperature', title: 'Temperature', type: 'number', value: 0.3 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }, { id: 'selectedPath', title: '选中路径' }],
  },
  wait: {
    type: 'wait',
    name: '等待',
    description: '暂停工作流执行一段时间',
    icon: 'clock',
    color: '#F59E0B',
    category: 'logic',
    nodeCategory: 'blocks',
    priority: 'P1',
    subBlocks: [
      { id: 'timeValue', title: '等待时长', type: 'number', value: 10, required: true },
      { id: 'timeUnit', title: '时间单位', type: 'select', value: 'seconds', options: [{ label: '秒', value: 'seconds' }, { label: '分钟', value: 'minutes' }, { label: '小时', value: 'hours' }, { label: '天', value: 'days' }] },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  human_approval: {
    type: 'human_approval',
    name: '人工确认',
    description: '暂停工作流，等待用户批准或拒绝后继续',
    icon: 'check-circle',
    color: '#F97316',
    category: 'logic',
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [
      { id: 'title', title: '确认标题', type: 'input', value: '请确认后继续', required: true },
      { id: 'message', title: '确认说明', type: 'textarea', placeholder: '说明需要确认的内容、风险和影响。', rows: 4, required: true },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }, { id: 'approved', title: '已批准', valueType: 'boolean' }],
  },
  search: {
    type: 'search',
    name: '联网查询',
    description: '搜索条目，并可按固定流程读取静态或动态网页内容',
    icon: 'search',
    color: '#3B82F6',
    category: 'integration',
    nodeCategory: 'tools',
    priority: 'P1',
    subBlocks: [
      { id: 'query', title: '搜索查询', type: 'textarea', placeholder: '输入搜索关键词', rows: 3, required: true },
      {
        id: 'fetchMode', title: '查询模式', type: 'select', value: 'static',
        options: [
          { label: '仅搜索条目', value: 'search_only' },
          { label: '搜索并读取静态正文', value: 'static' },
          { label: '搜索并增强读取', value: 'enhanced' },
        ],
        helper: '静态模式不启动浏览器；增强模式仅在页面明确不完整时升级。',
      },
      { id: 'engines', title: '搜索引擎', type: 'input', placeholder: '如 baidu,sogou,bing（留空使用默认）' },
      { id: 'lang', title: '搜索语言', type: 'select', value: 'zh', options: [{ label: '中文', value: 'zh' }, { label: '英文', value: 'en' }, { label: '自动', value: 'auto' }] },
      {
        id: 'recallMode', title: '召回模式', type: 'select', value: 'auto',
        options: [{ label: '自动', value: 'auto' }, { label: '聚焦', value: 'focused' }, { label: '均衡', value: 'balanced' }, { label: '广泛', value: 'broad' }],
      },
      { id: 'maxResults', title: '返回条数', type: 'number', placeholder: '留空自动决定' },
      { id: 'fetchMaxResults', title: '读取前 N 个结果', type: 'number', value: 3, condition: { field: 'fetchMode', value: ['static', 'enhanced'] } },
      { id: 'fetchMaxChars', title: '每页正文字符上限', type: 'number', value: 12000, condition: { field: 'fetchMode', value: ['static', 'enhanced'] } },
      { id: 'dynamicMaxResults', title: '最多增强读取条数', type: 'number', value: 1, helper: '范围 0-3，不使用 AI 浏览器兜底。', condition: { field: 'fetchMode', value: 'enhanced' } },
      {
        id: 'timeRange', title: '时间范围', type: 'select', value: '',
        options: [{ label: '不限', value: '' }, { label: '一天内', value: 'day' }, { label: '一周内', value: 'week' }, { label: '一月内', value: 'month' }, { label: '一年内', value: 'year' }],
      },
      { id: 'searxngUrl', title: 'SearXNG 地址', type: 'input', placeholder: '留空使用平台配置' },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [
      { id: 'output', title: '输出' },
      { id: 'results', title: '搜索结果' },
      { id: 'fetchedPages', title: '网页正文' },
      { id: 'quality', title: '搜索质量' },
    ],
  },
  translate: {
    type: 'translate',
    name: '翻译',
    description: '使用 LLM 将文本翻译为目标语言',
    icon: 'languages',
    color: '#FF4B4B',
    category: 'ai',
    nodeCategory: 'blocks',
    priority: 'P1',
    subBlocks: [
      { id: 'text', title: '待翻译文本', type: 'textarea', placeholder: '输入要翻译的文本', rows: 4, required: true },
      { id: 'targetLanguage', title: '目标语言', type: 'input', placeholder: '例如：英语、日语、法语', required: true },
      { id: 'model', title: '模型', type: 'model-select', placeholder: '留空使用全局模型配置' },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  evaluator: {
    type: 'evaluator',
    name: '评估器',
    description: '使用 LLM 对内容按指标进行评分评估',
    icon: 'bar-chart',
    color: '#8B5CF6',
    category: 'ai',
    nodeCategory: 'blocks',
    priority: 'P1',
    subBlocks: [
      { id: 'content', title: '待评估内容', type: 'textarea', placeholder: '输入要评估的内容', rows: 4, required: true },
      { id: 'metrics', title: '评估指标', type: 'textarea', placeholder: '[{"name":"质量","description":"内容质量","range":{"min":1,"max":10}}]', rows: 3, required: true },
      { id: 'model', title: '模型', type: 'model-select', placeholder: '留空使用全局模型配置' },
      { id: 'temperature', title: 'Temperature', type: 'number', value: 0.3 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }, { id: 'scores', title: '评分结果' }],
  },
  datetime: {
    type: 'datetime',
    name: '日期时间',
    description: '获取当前时间，按指定格式和时区输出',
    icon: 'clock',
    color: '#6366F1',
    category: 'core',
    nodeCategory: 'blocks',
    priority: 'P1',
    subBlocks: [
      {
        id: 'format',
        title: '日期格式',
        type: 'select',
        value: '%Y-%m-%d %H:%M:%S',
        options: [
          { label: '2026-06-15 14:30:00', value: '%Y-%m-%d %H:%M:%S' },
          { label: '2026-06-15 14:30', value: '%Y-%m-%d %H:%M' },
          { label: '2026-06-15', value: '%Y-%m-%d' },
          { label: '2026/06/15', value: '%Y/%m/%d' },
          { label: '2026年06月15日 14:30:00', value: '%Y年%m月%d日 %H:%M:%S' },
          { label: '2026年06月15日', value: '%Y年%m月%d日' },
          { label: '14:30:00', value: '%H:%M:%S' },
          { label: '14:30', value: '%H:%M' },
          { label: '2026-06-15T14:30:00 (ISO)', value: '%Y-%m-%dT%H:%M:%S' },
        ],
        helper: '选择输出的日期时间格式。',
      },
      {
        id: 'timezone',
        title: '时区',
        type: 'select',
        value: 'Asia/Shanghai',
        options: [
          { label: '北京时间 (UTC+8)', value: 'Asia/Shanghai' },
          { label: '东京时间 (UTC+9)', value: 'Asia/Tokyo' },
          { label: '纽约时间 (UTC-5)', value: 'America/New_York' },
          { label: '伦敦时间 (UTC+0)', value: 'Europe/London' },
          { label: 'UTC', value: 'UTC' },
        ],
        helper: '选择时区，输出的日期时间将按此时区格式化。',
      },
    ],
    // 当前时间由节点自身按配置生成，不接收运行时用户输入。
    inputs: [{ id: 'input', title: '输入' }],
    runtimeInputs: [],
    outputs: [{ id: 'datetime', title: '日期时间' }],
  },
  knowledge: {
    type: 'knowledge',
    name: '知识库检索',
    description: '从知识库检索相关文档，支持语义、全文、混合和关键词检索',
    icon: 'database',
    color: '#22C55E',
    category: 'ai',
    nodeCategory: 'blocks',
    priority: 'P0',
    subBlocks: [
      {
        id: 'knowledgeBaseId',
        title: '知识库',
        type: 'knowledge-base-selector',
        placeholder: '选择知识库',
        required: true,
      },
      {
        id: 'query',
        title: '查询文本',
        type: 'textarea',
        placeholder: '输入搜索查询，支持 {{start.query}} 或 {{节点ID.输出字段}} 引用',
        required: true,
      },
      {
        id: 'retrievalMethod',
        title: '检索方法',
        type: 'select',
        value: 'hybrid_search',
        options: [
          { value: 'semantic_search', label: '语义检索' },
          { value: 'full_text_search', label: '全文检索' },
          { value: 'hybrid_search', label: '混合检索' },
          { value: 'keyword_search', label: '关键词检索' },
        ],
      },
      {
        id: 'topK',
        title: '返回数量',
        type: 'number',
        value: 5,
        placeholder: '返回结果数量（默认 5）',
      },
      {
        id: 'scoreThreshold',
        title: '分数阈值',
        type: 'number',
        placeholder: '低于此分数的结果会被过滤（默认 0.0）',
      },
    ],
    inputs: [{ id: 'query', title: '查询' }],
    outputs: [{ id: 'documents', title: '文档' }],
  },
  table: {
    type: 'table',
    name: '数据表',
    description: '查询、插入、更新或删除工作区数据表行',
    icon: 'database',
    color: '#0f9f6e',
    category: 'integration',
    nodeCategory: 'tools',
    priority: 'P0',
    subBlocks: [
      {
        id: 'operation',
        title: '操作',
        type: 'dropdown',
        value: 'query_rows',
        options: [
          { label: '查询行', value: 'query_rows' },
          { label: '按 ID 获取行', value: 'get_row' },
          { label: '获取 Schema', value: 'get_schema' },
          { label: '插入行', value: 'insert_row' },
          { label: '批量插入', value: 'batch_insert_rows' },
          { label: 'Upsert 行', value: 'upsert_row' },
          { label: '按 ID 更新行', value: 'update_row' },
          { label: '按过滤更新', value: 'update_rows_by_filter' },
          { label: '按 ID 删除行', value: 'delete_row' },
          { label: '按过滤删除', value: 'delete_rows_by_filter' },
        ],
      },
      { id: 'tableId', title: '数据表 ID', type: 'input', placeholder: 'tbl_xxx', required: true },
      { id: 'rowId', title: '行 ID', type: 'input', placeholder: '{{table.rows[0].id}}' },
      { id: 'filter', title: '过滤条件 JSON', type: 'json', value: {}, helper: '例如 {"status":"todo"} 或 {"age":{"$gte":18}}' },
      { id: 'sort', title: '排序 JSON', type: 'json', value: {}, helper: '例如 {"createdAt":"desc"}' },
      { id: 'rowData', title: '行数据 JSON', type: 'json', value: {}, helper: '键可以使用列名或列 ID' },
      { id: 'rowsData', title: '批量行数据 JSON', type: 'json', value: [] },
      { id: 'conflictTarget', title: '唯一列', type: 'input', placeholder: 'Upsert 使用的唯一列名或列 ID' },
      { id: 'limit', title: '限制', type: 'number', value: 100 },
      { id: 'offset', title: '偏移', type: 'number', value: 0 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  file: {
    type: 'file',
    name: '文件',
    description: '文件操作：读取、写入、追加、下载、压缩、解压、分享',
    icon: 'file-search',
    color: '#F59E0B',
    category: 'integration',
    nodeCategory: 'tools',
    priority: 'P1',
    subBlocks: [
      {
        id: 'operation',
        title: '操作',
        type: 'dropdown',
        value: 'read',
        options: [
          { label: '读取元数据', value: 'read' },
          { label: '读取内容', value: 'get_content' },
          { label: '写入内容（覆盖）', value: 'write' },
          { label: '追加内容', value: 'append' },
          { label: '从 URL 下载', value: 'fetch' },
          { label: '压缩多个文件', value: 'compress' },
          { label: '解压 ZIP', value: 'decompress' },
          { label: '生成分享链接', value: 'sharing' },
        ],
        helper: '选择文件操作类型。',
      },
      {
        id: 'fileId',
        title: '文件 ID',
        type: 'input',
        placeholder: '输入文件 ID 或 {{fileId}}',
        required: true,
        condition: { field: 'operation', value: ['read', 'get_content', 'write', 'append', 'decompress', 'sharing'] },
        helper: '要操作的文件 ID。',
      },
      {
        id: 'content',
        title: '文件内容',
        type: 'textarea',
        placeholder: '输入要写入或追加的文本内容，支持 {{变量}} 引用',
        rows: 6,
        condition: { field: 'operation', value: ['write', 'append'] },
        helper: '仅在写入/追加操作时使用。',
      },
      {
        id: 'url',
        title: '下载 URL',
        type: 'input',
        placeholder: 'https://example.com/file.pdf',
        condition: { field: 'operation', value: ['fetch'] },
        helper: '仅在「从 URL 下载」操作时使用。',
      },
      {
        id: 'fileIds',
        title: '文件 ID 列表',
        type: 'input',
        placeholder: 'file_id_1, file_id_2',
        condition: { field: 'operation', value: ['compress'] },
        helper: '多个 ID 用逗号分隔。',
      },
      {
        id: 'name',
        title: '目标文件名',
        type: 'input',
        placeholder: 'archive.zip 或 output.txt',
        condition: { field: 'operation', value: ['fetch', 'compress', 'sharing'] },
        helper: '下载/压缩/分享时指定文件名。',
      },
      {
        id: 'expiresHours',
        title: '链接有效期（小时）',
        type: 'input',
        placeholder: '24',
        condition: { field: 'operation', value: ['sharing'] },
        helper: '默认 24 小时。',
      },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'output', title: '输出' }],
  },
  schedule_trigger: {
    type: 'schedule_trigger',
    name: '定时触发',
    description: '按分钟、每天或每周自动运行当前工作流；V1 使用单实例调度服务。',
    icon: 'clock',
    color: '#8B5CF6',
    category: 'trigger',
    nodeCategory: 'blocks',
    priority: 'P0',
    flow: { acceptsIncoming: false, emitsOutgoing: true, targetHandle: 'input' },
    subBlocks: [
      { id: 'enabled', title: '启用计划', type: 'switch', value: true },
      { id: 'scheduleType', title: '调度类型', type: 'select', value: 'daily', options: [{ label: '按分钟', value: 'interval' }, { label: '每天', value: 'daily' }, { label: '每周', value: 'weekly' }] },
      { id: 'intervalMinutes', title: '间隔分钟', type: 'number', value: 60, condition: { field: 'scheduleType', value: 'interval' } },
      { id: 'timeOfDay', title: '执行时间', type: 'input', value: '09:00', placeholder: 'HH:MM', condition: { field: 'scheduleType', value: ['daily', 'weekly'] } },
      { id: 'weekdays', title: '星期（0-6）', type: 'json', value: [0], helper: '0 表示周一，6 表示周日。', condition: { field: 'scheduleType', value: 'weekly' } },
      { id: 'timezone', title: '时区', type: 'input', value: 'Asia/Shanghai', required: true },
      { id: 'inputs', title: '固定输入', type: 'json', value: {}, helper: '每次定时运行注入工作流的 JSON 对象。' },
    ],
    inputs: [],
    outputs: [{ id: 'output', title: '输出' }],
  },
  json: {
    type: 'json', name: 'JSON 处理', description: '解析、读取、写入或序列化 JSON', icon: 'braces', color: '#2563EB', category: 'core', nodeCategory: 'blocks', priority: 'P1',
    subBlocks: [
      { id: 'operation', title: '操作', type: 'select', value: 'parse', options: [{ label: '解析', value: 'parse' }, { label: '读取字段', value: 'get' }, { label: '写入字段', value: 'set' }, { label: '序列化', value: 'stringify' }] },
      { id: 'value', title: 'JSON 输入', type: 'json', value: {} },
      { id: 'path', title: '字段路径', type: 'input', placeholder: 'customer.name' },
      { id: 'setValue', title: '写入值', type: 'textarea', placeholder: '新值或 {{变量}}' },
    ], inputs: [{ id: 'input', title: '输入' }], outputs: [{ id: 'output', title: '输出' }],
  },
  list: {
    type: 'list', name: '列表处理', description: '规范化、读取、切片、过滤或连接列表', icon: 'list', color: '#0891B2', category: 'core', nodeCategory: 'blocks', priority: 'P1',
    subBlocks: [
      { id: 'operation', title: '操作', type: 'select', value: 'normalize', options: [{ label: '规范化', value: 'normalize' }, { label: '长度', value: 'length' }, { label: '第一项', value: 'first' }, { label: '最后一项', value: 'last' }, { label: '连接文本', value: 'join' }, { label: '切片', value: 'slice' }, { label: '过滤空值', value: 'filter_empty' }] },
      { id: 'items', title: '列表输入', type: 'json', value: [] },
      { id: 'separator', title: '连接符', type: 'input', value: '\n' },
      { id: 'start', title: '开始位置', type: 'number', value: 0 },
      { id: 'end', title: '结束位置', type: 'number' },
    ], inputs: [{ id: 'input', title: '输入' }], outputs: [{ id: 'output', title: '输出' }, { id: 'items', title: '列表' }],
  },
  'var-agg': {
    type: 'var-agg', name: '变量聚合', description: '从互斥分支选择首个非空结果或收集全部结果', icon: 'combine', color: '#9333EA', category: 'core', nodeCategory: 'blocks', priority: 'P1',
    subBlocks: [
      { id: 'variables', title: '聚合变量', type: 'json', value: [], helper: '变量引用数组，例如 ["branch_a.output", "branch_b.output"]' },
      { id: 'mode', title: '聚合模式', type: 'select', value: 'first_non_empty', options: [{ label: '首个非空值', value: 'first_non_empty' }, { label: '收集全部', value: 'collect' }] },
    ], inputs: [{ id: 'input', title: '输入' }], outputs: [{ id: 'output', title: '输出' }],
  },
  'param-extract': {
    type: 'param-extract',
    name: '参数提取',
    description: '使用大模型从自然语言提取结构化参数',
    icon: 'braces',
    color: '#7C3AED',
    category: 'ai',
    nodeCategory: 'blocks',
    priority: 'P1',
    subBlocks: [
      { id: 'text', title: '待提取文本', type: 'textarea', placeholder: '{{start.query}}', rows: 4 },
      { id: 'parameters', title: '参数定义', type: 'json', value: [], required: true, helper: '每项包含 name、type、description、required 和可选 default。' },
      { id: 'instruction', title: '提取指令', type: 'textarea', placeholder: '补充字段识别规则和边界', rows: 3 },
      { id: 'model', title: '模型', type: 'model-select', placeholder: '留空使用全局模型配置' },
      { id: 'temperature', title: 'Temperature', type: 'number', value: 0.1 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [{ id: 'params', title: '参数' }],
  },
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
  outputs: string[],
  nodeCategory: NodeCategory = 'blocks',
): BlockConfig {
  return {
    type,
    name,
    description,
    icon,
    color,
    category,
    nodeCategory,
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
    nodeCategory: 'tools',
    priority,
    subBlocks: [
      { id: 'webhookUrl', title: 'Webhook URL', type: 'input', placeholder: 'https://hooks.example.com/...' },
      { id: 'message', title: '消息内容', type: 'textarea', placeholder: '{{llm.output}}', rows: 4 },
    ],
    inputs: [{ id: 'input', title: '输入' }],
    outputs: [
      { id: 'sent', title: '已发送' },
      { id: 'status', title: '状态码' },
      { id: 'channel', title: '渠道' },
    ],
  }
}

export function getBlock(type: string): BlockConfig | undefined {
  return blocks[type]
}

Object.assign(blocks, {
  parallel: {
    type: 'parallel', name: '并行分支', description: '将流程拆分为多个下游分支执行。',
    icon: 'parallel', color: '#6366F1', category: 'logic', nodeCategory: 'blocks', priority: 'P1',
    subBlocks: [], inputs: [{ id: 'input', title: '输入' }], outputs: [{ id: 'output', title: '输出' }],
  },
  merge: {
    type: 'merge', name: '汇合', description: '收集多个分支输出后继续执行。',
    icon: 'merge', color: '#0EA5E9', category: 'logic', nodeCategory: 'blocks', priority: 'P1',
    subBlocks: [], inputs: [{ id: 'input', title: '输入' }], outputs: [{ id: 'output', title: '输出' }, { id: 'items', title: '结果', valueType: 'object' }],
  },
} satisfies Record<string, BlockConfig>)

/**
 * Applies the backend canonical node schema while retaining UI-only metadata
 * (icon, color and specialised editor components) from this client registry.
 */
export function hydrateBlockSchemas(schemas: NodeSchemaProjection[]): void {
  const backendTypes = new Set(schemas.map((schema) => schema.type))
  for (const block of Object.values(blocks)) {
    if (!backendTypes.has(block.type)) block.handlerAvailable = false
  }

  for (const schema of schemas) {
    const block = blocks[schema.type] || {
      type: schema.type,
      name: schema.name,
      description: schema.description,
      icon: schema.type,
      color: '#64748B',
      category: schema.category,
      nodeCategory: schema.nodeCategory,
      priority: schema.priority,
      subBlocks: [],
      inputs: [],
      outputs: [],
    }
    const localFields = new Map(block.subBlocks.map((field) => [field.id, field]))
    const canonicalFields: SubBlockConfig[] = schema.subBlocks.map((field) => {
      const local = localFields.get(field.id)
      const { defaultValue, options, ...canonical } = field
      return {
        ...local,
        ...canonical,
        value: defaultValue !== undefined ? defaultValue : local?.value,
        options: options?.map((option) => (
          typeof option === 'string' ? { label: option, value: option } : option
        )),
        // These are presentation-only hints and deliberately remain local.
        rows: local?.rows,
        condition: local?.condition,
      }
    })
    blocks[schema.type] = {
      ...block,
      name: schema.name,
      description: schema.description,
      category: schema.category,
      nodeCategory: schema.nodeCategory,
      priority: schema.priority,
      inputs: schema.inputs,
      outputs: schema.outputs,
      runtimeInputs: schema.runtimeInputs,
      flow: schema.flow,
      handlerAvailable: schema.handlerAvailable,
      // Semantic fields come from the backend canonical contract. The merge
      // above retains only UI presentation hints such as rows/condition.
      subBlocks: canonicalFields,
    }
  }
}

// v3.0 细粒度节点库冻结（V30-WP-FRZ-2）：节点库（新建/编辑的添加面）不再提供冻结类型。
// 清单与后端 app/core/nodes/catalog.py FROZEN_NODE_TYPES 保持同步——新增节点类型须两侧同批归类；
// 存量流程渲染仍经 getBlock()（不过滤），冻结节点显示 legacy 标识。
export const FROZEN_BLOCK_TYPES: ReadonlySet<string> = new Set([
  'agent',
  'api',
  'calculator',
  'classifier',
  'code',
  'datetime',
  'evaluator',
  'file',
  'file_parser',
  'human_approval',
  'json',
  'knowledge',
  'list',
  'llm',
  'param-extract',
  'router',
  'search',
  'table',
  'template',
  'tool',
  'translate',
  'var-agg',
  'variable',
  'wait',
])

export function isFrozenBlockType(type: string): boolean {
  return FROZEN_BLOCK_TYPES.has(type)
}

export function getAllBlocks(): BlockConfig[] {
  return Object.values(blocks).filter((block) => !FROZEN_BLOCK_TYPES.has(block.type))
}

export function getBlocksByCategory(category: BlockConfig['category']): BlockConfig[] {
  return Object.values(blocks).filter((block) => block.category === category && !FROZEN_BLOCK_TYPES.has(block.type))
}

export function getBlocksByNodeCategory(nodeCategory: NodeCategory): BlockConfig[] {
  return Object.values(blocks).filter((block) => block.nodeCategory === nodeCategory && !FROZEN_BLOCK_TYPES.has(block.type))
}

export function getAllBlockTypes(): string[] {
  return Object.keys(blocks)
}
