import type { BlockConfig } from './types'

export const LLMBlock: BlockConfig = {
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
    { id: 'useUpstreamInput', title: '使用上游输入', type: 'switch', value: true, helper: '关闭后，即使节点有连线，也不会把上游输出作为当前节点输入。' },
    { id: 'model', title: '模型', type: 'model-select', placeholder: '留空使用全局模型配置' },
    { id: 'contextEnabled', title: '启用上下文', type: 'switch', value: false },
    { id: 'contextVariable', title: '上下文变量', type: 'variable', placeholder: '{{knowledge.documents}}', condition: { field: 'contextEnabled', value: 'true' } },
    { id: 'visionEnabled', title: '启用视觉', type: 'switch', value: false },
    { id: 'visionVariable', title: '视觉输入变量', type: 'variable', placeholder: '{{start.files}}', condition: { field: 'visionEnabled', value: 'true' } },
    { id: 'structuredOutputEnabled', title: '结构化输出', type: 'switch', value: false },
    { id: 'responseFormat', title: '输出 Schema', type: 'code', rows: 8, placeholder: '{\n  "type": "object",\n  "properties": {\n    "result": { "type": "string" }\n  },\n  "required": ["result"]\n}', condition: { field: 'structuredOutputEnabled', value: 'true' } },
    { id: 'temperature', title: 'Temperature', type: 'number', value: 0.7 },
    { id: 'maxTokens', title: 'Max Output Tokens', type: 'number', value: 4096 },
  ],
  inputs: [{ id: 'input', title: '输入' }],
  outputs: [{ id: 'output', title: '输出' }],
}
