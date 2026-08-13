/**
 * Block 类型定义（参考 Sim blocks/types.ts 简化版）。
 * Block = 工作流中的节点类型（LLM、条件、代码、API 等）。
 */

export interface SubBlockConfig {
  id: string
  title: string
  type:
    | 'input'
    | 'textarea'
    | 'select'
    | 'dropdown'
    | 'number'
    | 'code'
    | 'switch'
    | 'json'
    | 'variables'
    | 'variable'
    | 'model-select'
    | 'agent-selector'
    | 'end-outputs'
    | 'knowledge-base-selector'
    | 'condition-builder'
    | 'tool-array'
    | 'tool-selector'
    | 'tool-input'
    | 'integration-tool'
    | 'messages-input'
    | 'skill-selector'
    | 'response-format'
    | 'input-format'
    | 'iteration-config'
    | 'loop-config'
  placeholder?: string
  value?: unknown
  options?: { label: string; value: string }[]
  rows?: number
  helper?: string
  required?: boolean
  condition?: { field: string; value: string | string[] }
}

export type NodeCategory = 'blocks' | 'tools'

export interface BlockFlowConfig {
  acceptsIncoming: boolean
  emitsOutgoing: boolean
  targetHandle: string
}

export interface BlockPortConfig {
  id: string
  title: string
  valueType?: 'string' | 'number' | 'boolean' | 'object' | 'array' | 'file' | 'any'
}

export interface BlockConfig {
  type: string
  name: string
  description: string
  longDescription?: string
  icon: string
  color: string
  category: 'trigger' | 'ai' | 'core' | 'logic' | 'integration' | 'communication' | 'blocks'
  nodeCategory: NodeCategory
  priority: 'P0' | 'P1' | 'P2'
  /**
   * Runtime availability returned by the backend node registry.  ``undefined``
   * is retained for the bundled offline registry so the editor stays usable
   * while the schema request is still loading.
   */
  handlerAvailable?: boolean
  subBlocks: SubBlockConfig[]
  /** 单节点测试时需要用户提供的运行时参数；省略时沿用 inputs。 */
  runtimeInputs?: BlockPortConfig[]
  /** 控制流能力来自规范节点 schema，独立于 inputs/runtimeInputs。 */
  flow?: BlockFlowConfig
  inputs: BlockPortConfig[]
  outputs: BlockPortConfig[]
  tools?: { access: string[] }
  /** 触发器配置（对齐 Sim triggers 字段） */
  triggers?: {
    enabled: boolean
    available: string[]
  }
}

export interface BlockState {
  id: string
  type: string
  name: string
  position: { x: number; y: number }
  subBlockValues: Record<string, unknown>
  enabled: boolean
}
