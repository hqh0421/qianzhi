'use client'

import { useMemo } from 'react'
import { getAllBlocks, getBlock } from '@/blocks/registry'

const ENTRY_BLOCKS = new Set(['start', 'webhook', 'schedule', 'trigger', 'trigger-plugin'])
const TERMINAL_BLOCKS = new Set(['end'])

export function useAvailableNextBlocks(blockType?: string) {
  return useMemo(() => {
    if (!blockType || TERMINAL_BLOCKS.has(blockType)) {
      return []
    }

    const current = getBlock(blockType)
    const currentIsTrigger = current?.category === 'trigger'

    return getAllBlocks().filter((block) => {
      // Never offer a node that the backend has declared non-executable. The
      // static registry deliberately leaves this undefined as an offline
      // startup fallback until /workflows/node-schemas has loaded.
      if (block.handlerAvailable === false)
        return false

      if (ENTRY_BLOCKS.has(block.type))
        return false

      if (!currentIsTrigger && block.category === 'trigger')
        return false

      return true
    })
  }, [blockType])
}
