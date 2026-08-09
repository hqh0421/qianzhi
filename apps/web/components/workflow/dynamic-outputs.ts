'use client'

import { getBlock } from '@/blocks/registry'
import { toIfElseConfig } from './editors/utils'

export type WorkflowOutputPort = {
  id: string
  title: string
}

// 与后端 backend/app/core/nodes/catalog.py 的 FALLIBLE_NODE_TYPES 保持一致。
// 可失败节点额外暴露一个 `error` 控制流端口，失败时路由到错误分支。
const FALLIBLE_BLOCK_TYPES = new Set<string>([
  'llm',
  'agent',
  'api',
  'tool',
  'code',
  'knowledge',
  'search',
  'table',
  'file',
  'file_parser',
  'classifier',
  'router',
  'evaluator',
  'translate',
  'iteration',
])

export function getNodeOutputPorts(
  blockType: string,
  subBlockValues?: Record<string, unknown>,
): WorkflowOutputPort[] {
  // 动态端口节点（start/agent/condition/classifier/router）的端口由配置生成，
  // 不依赖 registry 中的静态 outputs；未注册的节点（如 classifier）也能渲染端口。
  let outputs: WorkflowOutputPort[]

  if (blockType === 'start') {
    // ── start 节点：单个输出端口，变量通过 {{start.xxx}} 引用 ──
    outputs = [{ id: 'output', title: '输出' }]
  } else if (blockType === 'agent') {
    // ── agent 节点：单个输出端口，内容可引用 agent.content / agent.model / agent.tokens / agent.toolCalls ──
    outputs = [{ id: 'output', title: '输出' }]
  } else if (blockType === 'condition') {
    outputs = buildConditionPorts(subBlockValues)
  } else if (blockType === 'classifier') {
    // ── 分类器：按已声明的 categories 生成动态分支端口（与后端 GraphPlanner 一致）──
    outputs = buildClassifierPorts(subBlockValues)
  } else if (blockType === 'router') {
    // ── 路由器：按已声明的 routes 生成动态分支端口，端口 id 为 router-{id} ──
    outputs = buildRouterPorts(subBlockValues)
  } else {
    const block = getBlock(blockType)
    if (!block) return []
    if (blockType === 'loop' || blockType === 'iteration') {
      outputs = block.outputs
    } else {
      outputs = block.outputs.slice(0, 1)
    }
  }

  // 可失败节点追加错误分支端口；它是控制流端口，独立于数据输出。
  if (FALLIBLE_BLOCK_TYPES.has(blockType)) {
    outputs = [...outputs, { id: 'error', title: '错误' }]
  }

  return outputs
}

/** 把 subBlock 里可能是数组或 JSON 字符串的值统一解析为数组。 */
function parseJsonArray(value: unknown): Record<string, unknown>[] {
  if (Array.isArray(value)) {
    return value.filter((item): item is Record<string, unknown> => !!item && typeof item === 'object')
  }
  if (typeof value === 'string' && value.trim()) {
    try {
      const parsed = JSON.parse(value)
      return Array.isArray(parsed)
        ? parsed.filter((item): item is Record<string, unknown> => !!item && typeof item === 'object')
        : []
    } catch {
      return []
    }
  }
  return []
}

function buildClassifierPorts(subBlockValues?: Record<string, unknown>): WorkflowOutputPort[] {
  // 兼容历史字段 classes 与规范字段 categories。
  const categories = parseJsonArray(subBlockValues?.categories).length
    ? parseJsonArray(subBlockValues?.categories)
    : parseJsonArray(subBlockValues?.classes)
  if (!categories.length) {
    // 未声明分类时仍保留一个默认出端口，便于先连线再配置。
    return [{ id: 'output', title: '输出' }]
  }
  const seen = new Set<string>()
  const ports: WorkflowOutputPort[] = []
  for (const cat of categories) {
    const id = String(cat.id ?? cat.name ?? cat.label ?? '').trim()
    if (!id || seen.has(id)) continue
    seen.add(id)
    ports.push({ id, title: String(cat.name ?? id) })
  }
  return ports.length ? ports : [{ id: 'output', title: '输出' }]
}

function buildRouterPorts(subBlockValues?: Record<string, unknown>): WorkflowOutputPort[] {
  const routes = parseJsonArray(subBlockValues?.routes)
  if (!routes.length) {
    return [{ id: 'output', title: '输出' }]
  }
  const seen = new Set<string>()
  const ports: WorkflowOutputPort[] = []
  for (const route of routes) {
    const rawId = String(route.id ?? '').trim()
    if (!rawId) continue
    const id = `router-${rawId}`
    if (seen.has(id)) continue
    seen.add(id)
    ports.push({ id, title: String(route.name ?? rawId) })
  }
  return ports.length ? ports : [{ id: 'output', title: '输出' }]
}

function buildConditionPorts(subBlockValues?: Record<string, unknown>): WorkflowOutputPort[] {
  const config = toIfElseConfig(subBlockValues?.ifElseConfig)
  const branchTitleMap = new Map<string, string>()
  for (const branch of config._targetBranches || []) {
    if (branch?.id) {
      branchTitleMap.set(String(branch.id), String(branch.name || branch.id))
    }
  }

  const outputs: WorkflowOutputPort[] = []
  const seen = new Set<string>()

  config.cases.forEach((item, index) => {
    const id = String(item.case_id || '').trim()
    if (!id || seen.has(id)) return
    seen.add(id)
    outputs.push({
      id,
      title: branchTitleMap.get(id) || (index === 0 ? 'IF' : `ELIF ${index}`),
    })
  })

  if (!seen.has('false')) {
    outputs.push({
      id: 'false',
      title: branchTitleMap.get('false') || 'ELSE',
    })
  }

  return outputs
}
