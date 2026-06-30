'use client'

import { getBlock } from '@/blocks/registry'
import { toIfElseConfig } from './editors/utils'

export type WorkflowOutputPort = {
  id: string
  title: string
}

export function getNodeOutputPorts(
  blockType: string,
  subBlockValues?: Record<string, unknown>,
): WorkflowOutputPort[] {
  const block = getBlock(blockType)
  if (!block) return []
  if (blockType === 'loop' || blockType === 'iteration') return block.outputs
  if (blockType !== 'condition') return block.outputs.slice(0, 1)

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
