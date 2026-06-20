/**
 * 节点配置字段定义 — 对齐后端 catalog.py 的 subBlocks。
 * 每种节点类型定义可编辑的 config 字段，前端动态渲染表单。
 */

import type { WorkflowNodeType } from './workflows'

export type FieldDef = {
  key: string
  label: string
  type: 'text' | 'textarea' | 'number' | 'select' | 'json'
  placeholder?: string
  options?: string[]
  required?: boolean
  defaultValue?: unknown
}

const FIELDS: Record<string, FieldDef[]> = {
  // ── Trigger ──
  starter: [
    { key: 'variables', label: '输入变量', type: 'json', placeholder: '[{"id":"query","type":"paragraph","label":"用户输入","required":true}]', defaultValue: [{ id: 'query', type: 'paragraph', label: '用户输入', required: true }] },
  ],
  schedule: [
    { key: 'cron', label: 'Cron 表达式', type: 'text', placeholder: '0 9 * * *', required: true },
    { key: 'timezone', label: '时区', type: 'text', placeholder: 'Asia/Shanghai', defaultValue: 'Asia/Shanghai' },
  ],
  webhook: [
    { key: 'method', label: '方法', type: 'select', options: ['GET', 'POST', 'PUT', 'DELETE'], defaultValue: 'POST' },
    { key: 'path', label: '路径', type: 'text', placeholder: '/webhook/order' },
    { key: 'headers', label: '请求头', type: 'json', placeholder: '{}' },
  ],

  // ── AI ──
  llm: [
    { key: 'model', label: '模型', type: 'text', placeholder: 'deepseek-chat', required: true },
    { key: 'prompt', label: '提示词', type: 'textarea', placeholder: '你是一个专业的助手...', required: true },
    { key: 'systemMessage', label: 'System Message', type: 'textarea', placeholder: '系统提示词（可选）' },
    { key: 'temperature', label: 'Temperature', type: 'number', placeholder: '0.7', defaultValue: 0.7 },
    { key: 'maxTokens', label: 'Max Tokens', type: 'number', placeholder: '4000', defaultValue: 4000 },
  ],
  agent: [
    { key: 'messages', label: 'Messages', type: 'json', placeholder: '[{"role":"user","content":"{{input}}"}]', required: true },
    { key: 'model', label: '模型', type: 'text', placeholder: 'deepseek-chat' },
    { key: 'tools', label: '工具列表', type: 'json', placeholder: '[]' },
    { key: 'memoryType', label: '记忆类型', type: 'select', options: ['none', 'conversation', 'sliding_window', 'sliding_window_tokens'], defaultValue: 'none' },
    { key: 'maxSteps', label: '最大步数', type: 'number', placeholder: '5', defaultValue: 5 },
  ],
  classifier: [
    { key: 'categories', label: '分类列表', type: 'json', placeholder: '["售前","售后","投诉"]', required: true },
    { key: 'model', label: '模型', type: 'text', placeholder: 'deepseek-chat' },
    { key: 'input', label: '输入变量', type: 'text', placeholder: '{{input}}' },
  ],

  // ── Flow ──
  condition: [
    { key: 'variable', label: '判断变量', type: 'text', placeholder: '{{llm_1.output}}', required: true },
    { key: 'operator', label: '运算符', type: 'select', options: ['==', '!=', '>', '<', '>=', '<=', 'contains', 'not_contains', 'is_empty', 'is_not_empty'], required: true },
    { key: 'value', label: '比较值', type: 'text', placeholder: '售前咨询' },
  ],
  loop: [
    { key: 'items', label: '遍历变量', type: 'text', placeholder: '{{variable_1.output}}', required: true },
    { key: 'maxIterations', label: '最大迭代次数', type: 'number', placeholder: '10', defaultValue: 10 },
  ],
  iteration: [
    { key: 'items', label: '遍历变量', type: 'text', placeholder: '{{variable_1.output}}', required: true },
    { key: 'maxConcurrency', label: '最大并发', type: 'number', placeholder: '5', defaultValue: 5 },
  ],

  // ── Data ──
  variable: [
    { key: 'assignments', label: '变量赋值', type: 'json', placeholder: '[{"variable":"myVar","expression":"{{llm_1.output}}"}]', required: true },
  ],
  code: [
    { key: 'language', label: '语言', type: 'select', options: ['python', 'javascript'], defaultValue: 'python' },
    { key: 'code', label: '代码', type: 'textarea', placeholder: 'def main(input):\n  return {"result": input["query"]}', required: true },
  ],
  template: [
    { key: 'template', label: '模板', type: 'textarea', placeholder: '你好 {{name}}，你的订单 {{orderId}} 已发货。', required: true },
  ],
  param_extract: [
    { key: 'schema', label: '输出 Schema', type: 'json', placeholder: '{"type":"object","properties":{"name":{"type":"string"}}}', required: true },
    { key: 'input', label: '输入变量', type: 'text', placeholder: '{{input}}' },
  ],

  // ── Integration ──
  api: [
    { key: 'method', label: '方法', type: 'select', options: ['GET', 'POST', 'PUT', 'DELETE', 'PATCH'], defaultValue: 'POST' },
    { key: 'url', label: 'URL', type: 'text', placeholder: 'https://api.example.com/data', required: true },
    { key: 'headers', label: '请求头', type: 'json', placeholder: '{"Content-Type":"application/json"}' },
    { key: 'body', label: '请求体', type: 'json', placeholder: '{}' },
  ],
  http: [
    { key: 'method', label: '方法', type: 'select', options: ['GET', 'POST', 'PUT', 'DELETE', 'PATCH'], defaultValue: 'POST' },
    { key: 'url', label: 'URL', type: 'text', placeholder: 'https://api.example.com/data', required: true },
    { key: 'headers', label: '请求头', type: 'json', placeholder: '{}' },
    { key: 'body', label: '请求体', type: 'json', placeholder: '{}' },
  ],
  knowledge: [
    { key: 'knowledgeBaseId', label: '知识库 ID', type: 'text', required: true },
    { key: 'query', label: '查询内容', type: 'text', placeholder: '{{input}}' },
  ],

  // ── Output ──
  end: [
    { key: 'answer', label: '输出内容', type: 'textarea', placeholder: '{{llm_1.output}}', required: true },
  ],
  wecom: [
    { key: 'webhookUrl', label: 'Webhook URL', type: 'text', placeholder: 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...', required: true },
    { key: 'message', label: '消息内容', type: 'textarea', placeholder: '{{llm_1.output}}', required: true },
    { key: 'messageType', label: '消息类型', type: 'select', options: ['text', 'markdown'], defaultValue: 'text' },
  ],
  email: [
    { key: 'to', label: '收件人', type: 'text', placeholder: 'user@example.com', required: true },
    { key: 'subject', label: '主题', type: 'text', placeholder: '工作流通知' },
    { key: 'body', label: '正文', type: 'textarea', placeholder: '{{llm_1.output}}', required: true },
  ],
  slack: [
    { key: 'webhookUrl', label: 'Webhook URL', type: 'text', required: true },
    { key: 'channel', label: '频道', type: 'text', placeholder: '#general' },
    { key: 'message', label: '消息', type: 'textarea', placeholder: '{{llm_1.output}}', required: true },
  ],
  discord: [
    { key: 'webhookUrl', label: 'Webhook URL', type: 'text', required: true },
    { key: 'message', label: '消息', type: 'textarea', placeholder: '{{llm_1.output}}', required: true },
  ],

  // ── Utility ──
  error: [
    { key: 'errorMessage', label: '错误信息', type: 'textarea', placeholder: '执行出错：{{error}}', required: true },
  ],
  datetime: [
    { key: 'operation', label: '操作', type: 'select', options: ['now', 'format', 'parse', 'add', 'diff'], defaultValue: 'now' },
    { key: 'format', label: '格式', type: 'text', placeholder: 'YYYY-MM-DD HH:mm:ss' },
  ],
  calculator: [
    { key: 'expression', label: '表达式', type: 'text', placeholder: '{{a}} + {{b}}', required: true },
  ],
  file_search: [
    { key: 'query', label: '搜索内容', type: 'text', required: true },
    { key: 'paths', label: '搜索路径', type: 'json', placeholder: '["/docs"]' },
  ],
}

/**
 * 获取指定节点类型的配置字段定义。
 */
export function getNodeConfigFields(nodeType: WorkflowNodeType): FieldDef[] {
  return FIELDS[nodeType] || []
}
