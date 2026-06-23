'use client'

import { useMemo } from 'react'
import { getAllBlocks, getBlock } from '@/blocks/registry'

const ENTRY_BLOCKS = new Set(['starter', 'webhook', 'schedule', 'trigger', 'trigger-plugin'])
const TERMINAL_BLOCKS = new Set(['end'])

export function useAvailableNextBlocks(blockType?: string) {
  return useMemo(() => {
    if (!blockType || TERMINAL_BLOCKS.has(blockType)) {
      return []
    }

    const current = getBlock(blockType)
    const currentIsTrigger = current?.category === 'trigger'

    return getAllBlocks().filter((block) => {
      if (ENTRY_BLOCKS.has(block.type))
        return false

      if (!currentIsTrigger && block.category === 'trigger')
        return false

      return true
    })
  }, [blockType])
}
