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
    { id: 'prompt', title: 'Prompt', type: 'textarea', placeholder: '输入提示词...', rows: 4 },
    { id: 'systemPrompt', title: 'System Prompt', type: 'textarea', placeholder: '系统提示词（可选）', rows: 2 },
    { id: 'temperature', title: 'Temperature', type: 'number', value: 0.7 },
    { id: 'maxTokens', title: 'Max Tokens', type: 'number', value: 2000 },
  ],
  inputs: [{ id: 'input', title: '输入' }],
  outputs: [{ id: 'output', title: '输出' }, { id: 'tokens', title: 'Tokens' }],
}
