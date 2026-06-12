/**
 * Block 注册表（参考 Sim blocks/registry.ts 简化版）。
 * 统一管理所有可用的 Block 类型。
 */

import type { BlockConfig } from './types'
import { LLMBlock } from './llm'
import { ConditionBlock } from './condition'
import { CodeBlock } from './code'
import { ApiBlock } from './api-block'

const blocks: Record<string, BlockConfig> = {
  llm: LLMBlock,
  condition: ConditionBlock,
  code: CodeBlock,
  api: ApiBlock,
}

export function getBlock(type: string): BlockConfig | undefined {
  return blocks[type]
}

export function getAllBlocks(): BlockConfig[] {
  return Object.values(blocks)
}

export function getBlocksByCategory(category: BlockConfig['category']): BlockConfig[] {
  return Object.values(blocks).filter((b) => b.category === category)
}

export function getAllBlockTypes(): string[] {
  return Object.keys(blocks)
}
