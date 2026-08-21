import type { NodeCategory } from '@/blocks/types'

/** 画布工具栏节点分类标签 */
export const CANVAS_CATEGORY_LABELS: Record<string, string> = {
  blocks: '基础节点',
  trigger: '触发',
  ai: '模型能力',
  core: '数据处理',
  logic: '逻辑控制',
  integration: '系统集成',
  communication: '输出通知',
}

/** 画布工具栏 tab 标签 */
export const CANVAS_TAB_LABELS: Record<NodeCategory, string> = {
  blocks: '节点',
  tools: '工具',
}

/** 浮动面板节点分类标签（带 emoji） */
export const FLOATING_CATEGORY_LABELS: Record<string, string> = {
  trigger: '▶ 触发',
  ai: '\u{1F9E0} AI',
  core: '\u{1F527} 数据',
  logic: '\u{1F500} 逻辑',
  integration: '\u{1F517} 集成',
  communication: '\u{1F4E8} 通知',
}

/** 浮动面板 tab 标签 */
export const FLOATING_TAB_LABELS: Record<NodeCategory, string> = {
  blocks: '节点',
  tools: '工具',
}

/** 浮动面板集成的插件动作 */
export interface IntegrationPaletteTool {
  name: string
  title: string
  description: string
  category?: string
  service?: string
  approval?: boolean
}

/** 运行对话框文件上传 */
export interface UploadedRunFile {
  name: string
  size: number
  url: string
}

/** 格式化文件大小 */
export function formatFileSize(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.ceil(size / 1024)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

/** 发布表单字段 */
export type SurfaceField = 'toolEnabled' | 'assistantEnabled' | 'apiEnabled'

/** 发布表单值 */
export interface WorkflowPublishValues {
  displayName: string
  toolKey: string
  version: number
  description: string
  toolEnabled: boolean
  assistantEnabled: boolean
  apiEnabled: boolean
  assistantWelcomeMessage: string
}

/** 发布修订版本 */
export interface WorkflowPublicationRevision {
  id: string
  version: number
  active: boolean
  publishedAt: string
}

/** 发布摘要 */
export interface WorkflowPublicationSummary {
  id: string
  registryName: string
  displayName: string
  toolKey: string
  description: string
  enabled: boolean
  activeRevisionId: string | null
  draftChanged: boolean
  revisions: WorkflowPublicationRevision[]
  toolEnabled: boolean
  assistantEnabled: boolean
  apiEnabled: boolean
  assistantWelcomeMessage: string
}

/** 发布表面标签 */
export const surfaceLabels: Record<SurfaceField, { title: string; description: string; icon: string }> = {
  toolEnabled: {
    title: '智能体工具',
    description: '允许获得授权的智能体按输入契约调用。',
    icon: 'bot',
  },
  assistantEnabled: {
    title: '流程助手',
    description: '面向用户的固定流程入口，不经过智能体自主规划。',
    icon: 'workflow',
  },
  apiEnabled: {
    title: 'External API',
    description: '允许持有服务 API Key 的外部系统调用。',
    icon: 'braces',
  },
}
