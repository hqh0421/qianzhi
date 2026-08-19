'use client'

export type VariableItem = {
  id: string
  type: string
  label: string
  required?: boolean
  defaultValue?: string
}

export type EndOutputItem = {
  variable: string
  value: string
}

export type ConditionLogicalOperator = 'and' | 'or'

export type ConditionComparisonOperator =
  | 'contains'
  | 'not contains'
  | 'start with'
  | 'end with'
  | 'is'
  | 'is not'
  | 'empty'
  | 'not empty'
  | 'in'
  | 'not in'
  | '='
  | '>'
  | '<'
  | '>='
  | '<='

export type ConditionValueType = 'text' | 'number' | 'datetime' | 'variable'

export type IfElseConditionItem = {
  id: string
  variable_selector: string[]
  comparison_operator: ConditionComparisonOperator
  value_type?: ConditionValueType
  value?: string | string[] | number | null
}

export type IfElseCaseItem = {
  case_id: string
  logical_operator: ConditionLogicalOperator
  conditions: IfElseConditionItem[]
}

export type IfElseConfigValue = {
  _targetBranches: Array<{ id: string; name: string }>
  logical_operator: ConditionLogicalOperator
  cases: IfElseCaseItem[]
}

export const VARIABLE_TYPES = [
  { label: '短文本', value: 'text' },
  { label: '长文本', value: 'paragraph' },
  { label: '数字', value: 'number' },
  { label: '布尔', value: 'boolean' },
  { label: '文件', value: 'file' },
]

export const CONDITION_OPERATORS: Array<{ label: string; value: ConditionComparisonOperator; needsValue: boolean }> = [
  { label: '包含', value: 'contains', needsValue: true },
  { label: '不包含', value: 'not contains', needsValue: true },
  { label: '开头是', value: 'start with', needsValue: true },
  { label: '结尾是', value: 'end with', needsValue: true },
  { label: '等于', value: 'is', needsValue: true },
  { label: '不等于', value: 'is not', needsValue: true },
  { label: '为空', value: 'empty', needsValue: false },
  { label: '不为空', value: 'not empty', needsValue: false },
  { label: '在集合中', value: 'in', needsValue: true },
  { label: '不在集合中', value: 'not in', needsValue: true },
  { label: '=', value: '=', needsValue: true },
  { label: '>', value: '>', needsValue: true },
  { label: '<', value: '<', needsValue: true },
  { label: '>=', value: '>=', needsValue: true },
  { label: '<=', value: '<=', needsValue: true },
]

export const CONDITION_VALUE_TYPES: Array<{ label: string; value: ConditionValueType }> = [
  { label: '文本', value: 'text' },
  { label: '数字', value: 'number' },
  { label: '日期时间', value: 'datetime' },
  { label: '变量', value: 'variable' },
]

export const DEFAULT_IF_ELSE_CONFIG: IfElseConfigValue = {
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
          value_type: 'text',
          value: '',
        },
      ],
    },
  ],
}
