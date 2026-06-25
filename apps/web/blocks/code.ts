import type { BlockConfig } from './types'

export const CodeBlock: BlockConfig = {
  type: 'code',
  name: '代码执行',
  description: '执行 JavaScript/Python 代码',
  icon: 'code',
  color: '#10b981',
  category: 'core',
  priority: 'P0',
  subBlocks: [
    { id: 'code', title: 'Code', type: 'code', placeholder: 'return { result: input }', rows: 10, required: true },
    { id: 'useUpstreamInput', title: '使用上游输入', type: 'switch', value: true, helper: '关闭后，即使节点有连线，也不会把上游输出作为当前节点输入。' },
    { id: 'language', title: 'Language', type: 'dropdown', value: 'javascript', options: [
      { label: 'JavaScript', value: 'javascript' },
      { label: 'Python', value: 'python' },
    ]},
    { id: 'timeoutSeconds', title: 'Timeout Seconds', type: 'number', value: 30, helper: '节点执行超时时间，超过后工作流会标记该节点失败。' },
  ],
  inputs: [{ id: 'input', title: '输入' }],
  outputs: [{ id: 'output', title: '输出' }],
}
