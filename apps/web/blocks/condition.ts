import type { BlockConfig } from './types'

export const ConditionBlock: BlockConfig = {
  type: 'condition',
  name: '条件分支',
  description: '根据条件表达式分流执行',
  icon: 'git-branch',
  color: '#f59e0b',
  category: 'logic',
  priority: 'P0',
  subBlocks: [
    { id: 'condition', title: '条件表达式', type: 'input', placeholder: '例如: input.length > 0' },
    { id: 'operator', title: '操作符', type: 'select', value: 'equals', options: [
      { label: '等于', value: 'equals' },
      { label: '不等于', value: 'not_equals' },
      { label: '包含', value: 'contains' },
      { label: '大于', value: 'greater_than' },
      { label: '小于', value: 'less_than' },
      { label: '为空', value: 'is_empty' },
      { label: '不为空', value: 'is_not_empty' },
    ]},
    { id: 'value', title: '比较值', type: 'input', placeholder: '比较的目标值' },
  ],
  inputs: [{ id: 'input', title: '输入' }],
  outputs: [
    { id: 'true', title: 'True' },
    { id: 'false', title: 'False' },
  ],
}
