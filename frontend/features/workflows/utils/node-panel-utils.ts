import type { SubBlockConfig } from '@/blocks/types'
import { operatorNeedsValue, stringValue, toEndOutputs, toIfElseConfig } from '@/components/workflow/editors'

export function formatDuration(ms?: number) {
  if (!ms) return '0ms'
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(3)}s`
}

export function formatJson(value: unknown) {
  if (value === undefined || value === null || value === '') return '暂无数据'
  if (typeof value === 'string') return value
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

export function hasMeaningfulValue(value: unknown) {
  if (value === undefined || value === null || value === '') return false
  if (Array.isArray(value)) return value.length > 0
  if (typeof value === 'object') return Object.keys(value).length > 0
  return true
}

export function getOutputNumber(outputs: unknown, key: string) {
  if (!outputs || typeof outputs !== 'object') return undefined
  const value = (outputs as Record<string, unknown>)[key]
  if (typeof value === 'number') return value
  if (typeof value === 'string' && value.trim()) {
    const parsed = Number(value)
    return Number.isFinite(parsed) ? parsed : undefined
  }
  return undefined
}

export function getIterationTraces(outputs: unknown): Array<Record<string, unknown>> {
  if (!outputs || typeof outputs !== 'object') return []
  const traces = (outputs as Record<string, unknown>).traces
  return Array.isArray(traces)
    ? traces.filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === 'object')
    : []
}

export function validateSubBlock(subBlock: SubBlockConfig, value: unknown): string | undefined {
  if (subBlock.type === 'end-outputs') {
    const outputs = toEndOutputs(value)
    if (!outputs.length) return `${subBlock.title}不能为空`
    const invalidItem = outputs.find((item) => !item.variable.trim() || !item.value.trim())
    return invalidItem ? `${subBlock.title}不能为空` : undefined
  }
  if (subBlock.type === 'condition-builder') {
    const config = toIfElseConfig(value)
    if (!config.cases.length) return `${subBlock.title}至少需要一个 IF 条件分支`
    const invalidCase = config.cases.find((item) => !item.conditions.length)
    if (invalidCase) return `${subBlock.title}中的每个分支至少需要一个条件`
    const invalidCondition = config.cases
      .flatMap((item) => item.conditions)
      .find((item) => !item.variable_selector.length || !item.comparison_operator || (operatorNeedsValue(item.comparison_operator) && !String(item.value ?? '').trim()))
    return invalidCondition ? `${subBlock.title}中存在未填写完整的条件` : undefined
  }
  if (!subBlock.required) return undefined
  const v = stringValue(value).trim()
  if (!v || v === '0') return `${subBlock.title}不能为空`
  return undefined
}

export function getUpstreamNodeIds(targetNodeId: string, edges: Array<{ source: string, target: string }>) {
  const upstreamIds = new Set<string>()
  const pending = [targetNodeId]
  while (pending.length) {
    const targetId = pending.pop()
    if (!targetId) continue
    for (const edge of edges) {
      if (edge.target !== targetId || upstreamIds.has(edge.source)) continue
      upstreamIds.add(edge.source)
      pending.push(edge.source)
    }
  }
  return upstreamIds
}

export function actionKeyFingerprint(value: string) {
  return value.replace(/[^a-z0-9]/gi, '').toLowerCase()
}

export function readActionValue(payload: Record<string, unknown>, key: string) {
  if (key in payload) return payload[key]
  const fingerprint = actionKeyFingerprint(key)
  const legacyKey = Object.keys(payload).find((candidate) => actionKeyFingerprint(candidate) === fingerprint)
  return legacyKey ? payload[legacyKey] : undefined
}

export function writeActionValue(payload: Record<string, unknown>, key: string, value: unknown) {
  const fingerprint = actionKeyFingerprint(key)
  const withoutLegacyKeys = Object.fromEntries(
    Object.entries(payload).filter(([candidate]) => actionKeyFingerprint(candidate) !== fingerprint),
  )
  return { ...withoutLegacyKeys, [key]: value }
}

export function hasConfiguredActionValue(payload: Record<string, unknown>, key: string) {
  const value = readActionValue(payload, key)
  if (Array.isArray(value)) return value.some((item) => String(item).trim())
  if (value && typeof value === 'object') return Object.keys(value).length > 0
  return value !== undefined && value !== null && String(value).trim() !== ''
}
