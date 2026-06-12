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
    { id: 'language', title: '语言', type: 'select', value: 'javascript', options: [
      { label: 'JavaScript', value: 'javascript' },
      { label: 'Python', value: 'python' },
    ]},
    { id: 'code', title: '代码', type: 'code', placeholder: '// 在这里编写代码\nreturn input;', rows: 8 },
  ],
  inputs: [{ id: 'input', title: '输入' }],
  outputs: [{ id: 'output', title: '输出' }, { id: 'error', title: '错误' }],
}
