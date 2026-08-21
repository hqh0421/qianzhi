'use client'

import type {
  ConditionComparisonOperator,
  ConditionValueType,
  EndOutputItem,
  IfElseCaseItem,
  IfElseConditionItem,
  IfElseConfigValue,
  VariableItem,
} from './types'
import { CONDITION_OPERATORS, DEFAULT_IF_ELSE_CONFIG } from './types'

export function stringValue(value: unknown) {
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  if (value == null) return ''
  return JSON.stringify(value)
}

export function toObject(value: unknown): Record<string, unknown> {
  if (value && typeof value === 'object' && !Array.isArray(value)) return value as Record<string, unknown>
  if (typeof value === 'string' && value.trim()) {
    try {
      const parsed = JSON.parse(value)
      return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
    } catch {
      return {}
    }
  }
  return {}
}

export function toVariables(value: unknown): VariableItem[] {
  if (Array.isArray(value)) return value.map(normalizeVariable)
  if (typeof value === 'string' && value.trim()) {
    try {
      const parsed = JSON.parse(value)
      return Array.isArray(parsed) ? parsed.map(normalizeVariable) : []
    } catch {
      return []
    }
  }
  return []
}

export function toEndOutputs(value: unknown): EndOutputItem[] {
  if (!Array.isArray(value)) return []
  return value
    .filter((item): item is Record<string, unknown> => !!item && typeof item === 'object')
    .map((item) => ({
      variable: String(item.variable ?? ''),
      value: String(item.value ?? ''),
    }))
}

export function normalizeVariable(value: unknown): VariableItem {
  const item = value && typeof value === 'object' ? value as Partial<VariableItem> & { key?: string, name?: string, variable?: string, default?: string } : {}
  // LLM 生成的工作流用 name、Dify 兼容导入用 variable 作键名，统一归一到 id。
  const id = item.key || item.id || item.name || item.variable || 'query'
  return {
    id,
    label: item.label || '用户输入',
    // 后端/LLM 常写 JSON Schema 风格的 'string'，对齐为前端类型 'text'。
    type: item.type === 'string' ? 'text' : (item.type || 'paragraph'),
    required: item.required !== false,
    defaultValue: item.default ?? item.defaultValue,
  }
}

export function toIfElseConfig(value: unknown): IfElseConfigValue {
  const fallback: IfElseConfigValue = JSON.parse(JSON.stringify(DEFAULT_IF_ELSE_CONFIG)) as IfElseConfigValue
  const parsed = parseUnknownObject(value)
  if (!parsed) return fallback

  const targetBranches = Array.isArray(parsed._targetBranches)
    ? parsed._targetBranches
      .filter((item): item is { id?: unknown; name?: unknown } => !!item && typeof item === 'object')
      .map((item, index) => ({
        id: String(item.id ?? (index === 0 ? 'true' : 'false')),
        name: String(item.name ?? (index === 0 ? 'IF' : 'ELSE')),
      }))
    : fallback._targetBranches

  const cases: IfElseCaseItem[] = Array.isArray(parsed.cases)
    ? parsed.cases
      .filter((item): item is Record<string, unknown> => !!item && typeof item === 'object')
      .map((item, caseIndex): IfElseCaseItem => ({
        case_id: String(item.case_id ?? (caseIndex === 0 ? 'true' : `elif_${caseIndex}`)),
        logical_operator: item.logical_operator === 'or' ? 'or' : 'and',
        conditions: Array.isArray(item.conditions) && item.conditions.length
          ? item.conditions
            .filter((condition): condition is Record<string, unknown> => !!condition && typeof condition === 'object')
            .map((condition, conditionIndex): IfElseConditionItem => ({
              id: String(condition.id ?? `condition-${conditionIndex + 1}`),
              variable_selector: Array.isArray(condition.variable_selector)
                ? condition.variable_selector.map((part) => String(part))
                : [],
              comparison_operator: normalizeComparisonOperator(condition.comparison_operator),
              value_type: normalizeConditionValueType(condition.value_type),
              value: normalizeConditionValue(condition.value),
            }))
          : [createConditionItem(1)],
      }))
    : fallback.cases

  return {
    _targetBranches: targetBranches.length ? targetBranches : fallback._targetBranches,
    logical_operator: parsed.logical_operator === 'or' ? 'or' : 'and',
    cases: cases.length ? cases : fallback.cases,
  }
}

export function parseUnknownObject(value: unknown): Record<string, any> | null {
  if (value && typeof value === 'object' && !Array.isArray(value)) return value as Record<string, any>
  if (typeof value === 'string' && value.trim()) {
    try {
      const parsed = JSON.parse(value)
      return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed as Record<string, any> : null
    } catch {
      return null
    }
  }
  return null
}

export function createConditionItem(index: number): IfElseConditionItem {
  return {
    id: `condition-${Date.now()}-${index}`,
    variable_selector: [],
    comparison_operator: 'contains',
    value_type: 'text',
    value: '',
  }
}

export function normalizeComparisonOperator(value: unknown): ConditionComparisonOperator {
  const operator = String(value || 'contains') as ConditionComparisonOperator
  return CONDITION_OPERATORS.some((item) => item.value === operator) ? operator : 'contains'
}

export function normalizeConditionValue(value: unknown): string | string[] | number | null {
  if (Array.isArray(value)) return value.map((item) => String(item))
  if (typeof value === 'number') return value
  if (value == null) return ''
  return String(value)
}

export function normalizeConditionValueType(value: unknown): ConditionValueType {
  const candidate = String(value || 'text') as ConditionValueType
  return ['text', 'number', 'datetime', 'variable'].includes(candidate) ? candidate : 'text'
}

export function operatorNeedsValue(operator: ConditionComparisonOperator) {
  return CONDITION_OPERATORS.find((item) => item.value === operator)?.needsValue ?? true
}

export function parseVariableReference(value: string): string[] {
  const match = value.match(/^\{\{(.+?)\}\}$/)
  if (!match) return []
  return match[1].split('.').map((item) => item.trim()).filter(Boolean)
}
