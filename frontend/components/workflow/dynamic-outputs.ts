'use client'

import { getBlock } from '@/blocks/registry'
import { toIfElseConfig } from './editors/utils'

export type WorkflowOutputPort = { id: string, title: string }

/**
 * Data outputs are variable fields for mappings and template references.
 * They are never used to decide how many canvas connection handles render.
 */
export function getNodeDataOutputPorts(blockType: string): WorkflowOutputPort[] {
  if (blockType === 'start' || blockType === 'agent') return [{ id: 'output', title: '输出' }]
  return getBlock(blockType)?.outputs || [{ id: 'output', title: '输出' }]
}

/**
 * Canvas control-flow outputs. Ordinary nodes always expose exactly one
 * continuation handle; only explicit routing nodes expose branch handles.
 */
export function getNodeControlOutputPorts(
  blockType: string,
  subBlockValues?: Record<string, unknown>,
): WorkflowOutputPort[] {
  if (blockType === 'condition') return buildConditionPorts(subBlockValues)
  if (blockType === 'classifier') return buildClassifierPorts(subBlockValues)
  if (blockType === 'router') return buildRouterPorts(subBlockValues)
  if (blockType === 'loop') {
    return [{ id: 'item', title: '逐项处理' }, { id: 'done', title: '完成' }]
  }
  // Start is an entry but still has one outgoing control-flow continuation.
  return [{ id: 'output', title: '下一步' }]
}

// Compatibility export. New control-flow callers should use the explicit name.
export const getNodeOutputPorts = getNodeControlOutputPorts

function parseJsonArray(value: unknown): Record<string, unknown>[] {
  if (Array.isArray(value)) return value.filter((item): item is Record<string, unknown> => !!item && typeof item === 'object')
  if (typeof value !== 'string' || !value.trim()) return []
  try {
    const parsed = JSON.parse(value)
    return Array.isArray(parsed) ? parsed.filter((item): item is Record<string, unknown> => !!item && typeof item === 'object') : []
  } catch { return [] }
}

function buildClassifierPorts(values?: Record<string, unknown>): WorkflowOutputPort[] {
  const categories = parseJsonArray(values?.categories).length ? parseJsonArray(values?.categories) : parseJsonArray(values?.classes)
  const ports = categories.map((item) => ({ id: String(item.id ?? item.name ?? '').trim(), title: String(item.name ?? item.id ?? '') })).filter((item) => item.id)
  return ports.length ? ports : [{ id: 'output', title: '下一步' }]
}

function buildRouterPorts(values?: Record<string, unknown>): WorkflowOutputPort[] {
  const ports = parseJsonArray(values?.routes).map((item) => {
    const id = String(item.id ?? '').trim()
    return { id: id ? `router-${id}` : '', title: String(item.name ?? id) }
  }).filter((item) => item.id)
  return ports.length ? ports : [{ id: 'output', title: '下一步' }]
}

function buildConditionPorts(values?: Record<string, unknown>): WorkflowOutputPort[] {
  const config = toIfElseConfig(values?.ifElseConfig)
  const names = new Map((config._targetBranches || []).filter((item) => item?.id).map((item) => [String(item.id), String(item.name || item.id)]))
  const ports = config.cases.map((item, index) => ({ id: String(item.case_id || '').trim(), title: names.get(String(item.case_id || '')) || (index ? `ELIF ${index}` : 'IF') })).filter((item) => item.id)
  if (!ports.some((item) => item.id === 'false')) ports.push({ id: 'false', title: names.get('false') || 'ELSE' })
  return ports
}
