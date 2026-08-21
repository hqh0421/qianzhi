import type { Node } from 'reactflow'
import { getBlock } from '@/blocks/registry'

type StarterVariable = {
  key?: string
  id?: string
  name?: string
  variable?: string
  label?: string
}

export type VariableReferenceDisplay = {
  nodeId: string
  nodeName: string
  outputId: string
  outputTitle: string
  displayLabel: string
}

export type VariableReferenceSegment =
  | { type: 'text'; value: string }
  | {
      type: 'reference'
      raw: string
      nodeId: string
      outputId: string
      nodeName: string
      outputTitle: string
      displayLabel: string
    }

export function extractVariableReference(value: string): { nodeId: string; outputId: string } | null {
  const match = value.trim().match(/^\{\{\s*([^.{}\s]+)\.([^.{}\s]+)\s*\}\}$/)
  if (!match) return null
  return {
    nodeId: match[1],
    outputId: match[2],
  }
}

export function resolveVariableReferenceDisplay(
  value: string,
  nodes: Node[]
): VariableReferenceDisplay | null {
  const ref = extractVariableReference(value)
  if (!ref) return null

  const node = nodes.find((item) => item.id === ref.nodeId)
  if (!node) {
    return {
      nodeId: ref.nodeId,
      nodeName: ref.nodeId,
      outputId: ref.outputId,
      outputTitle: ref.outputId,
      displayLabel: `${ref.nodeId} / ${ref.outputId}`,
    }
  }

  const data = node.data as {
    blockType?: string
    name?: string
    subBlockValues?: Record<string, unknown>
  }
  const blockType = data.blockType || 'llm'
  const block = getBlock(blockType)
  const nodeName = data.name || block?.name || ref.nodeId

  const starterVariables = Array.isArray(data.subBlockValues?.variables)
    ? (data.subBlockValues?.variables as StarterVariable[])
    : []
  const dynamicOutputs = blockType === 'start' || blockType === 'webhook'
    ? [
        ...starterVariables
          .map((item) => {
            // 兼容 LLM 生成的 name / Dify 兼容的 variable 键名。
            const id = item?.key || item?.id || item?.name || item?.variable || ''
            return id ? { id: String(id), title: item.label || String(id) } : null
          })
          .filter((item): item is { id: string, title: string } => item !== null),
        { id: 'output', title: '输出' },
      ]
    : null
  const outputs = dynamicOutputs || block?.outputs || [{ id: 'output', title: '输出' }]
  const output = outputs.find((item) => item.id === ref.outputId)
  const outputTitle = output?.title || ref.outputId

  return {
    nodeId: ref.nodeId,
    nodeName,
    outputId: ref.outputId,
    outputTitle,
    displayLabel: `${nodeName} / ${outputTitle}`,
  }
}

export function renderVariableReferencesForDisplay(value: string, nodes: Node[]): string {
  return value.replace(/\{\{\s*([^.{}\s]+)\.([^.{}\s]+)\s*\}\}/g, (match) => {
    const display = resolveVariableReferenceDisplay(match, nodes)
    if (!display) return match
    return `{{${display.nodeName}.${display.outputTitle}}}`
  })
}

export function tokenizeVariableReferences(
  value: string,
  nodes: Node[]
): VariableReferenceSegment[] {
  const segments: VariableReferenceSegment[] = []
  const regex = /\{\{\s*([^.{}\s]+)\.([^.{}\s]+)\s*\}\}/g
  let lastIndex = 0
  let match: RegExpExecArray | null

  while ((match = regex.exec(value)) !== null) {
    if (match.index > lastIndex) {
      segments.push({
        type: 'text',
        value: value.slice(lastIndex, match.index),
      })
    }

    const raw = match[0]
    const display = resolveVariableReferenceDisplay(raw, nodes)
    if (display) {
      segments.push({
        type: 'reference',
        raw,
        nodeId: display.nodeId,
        outputId: display.outputId,
        nodeName: display.nodeName,
        outputTitle: display.outputTitle,
        displayLabel: display.displayLabel,
      })
    } else {
      segments.push({ type: 'text', value: raw })
    }

    lastIndex = regex.lastIndex
  }

  if (lastIndex < value.length) {
    segments.push({
      type: 'text',
      value: value.slice(lastIndex),
    })
  }

  if (segments.length === 0) {
    segments.push({ type: 'text', value })
  }

  return segments
}
