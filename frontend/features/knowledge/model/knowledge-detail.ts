export interface KnowledgeBase {
  id: string
  name: string
  description: string
  embedding_model: string
  embedding_provider: string
  indexing_technique: string
  parser_id: string
  enabled: boolean
  retrieval_config: Record<string, any>
}

export interface KnowledgeDocument {
  id: string
  name: string
  source_type: string
  status: string
  word_count: number
  token_count: number
  hit_count: number
  error_message: string
  enabled: boolean
  created_at: string
  path: string
}

export interface KnowledgeSegment {
  id: string
  content: string
  content_type?: string
  token_count: number
  hit_count: number
  enabled: boolean
  position: number
  created_at: string
  keywords: string[]
  block_type?: string
  parent_id?: string
  start_position?: number
}

export interface KnowledgeModelConfigItem {
  id: string
  name: string
  provider: string
  model: string
  is_default: boolean
}

export interface KnowledgeProcessRule {
  mode: string
  rules: {
    chunk_token_num?: number
    chunk_overlap?: number
    separator?: string
    strategy?: string
    similarity_threshold?: number
    window_step?: number
    parent_chunk_size?: number
    child_chunk_size?: number
    [key: string]: unknown
  }
}

export interface KnowledgeConfirmModalState {
  open: boolean
  title: string
  message: string
  type: 'success' | 'warning' | 'error'
  onConfirm?: () => void
  onSecondary?: () => void
  secondaryLabel?: string
}
export interface KnowledgeReindexResult {
  ok: boolean
  reindexed?: number
  total?: number
  errors?: Array<{ doc_id: string; error: string }>
  message?: string
}
export type KnowledgeDetailTab = 'documents' | 'hitTesting' | 'statistics' | 'settings'

export interface ContentTypeConfig {
  label: string
  color: string
  bg: string
  border: string
}

export const CONTENT_TYPE_CONFIG: Record<string, ContentTypeConfig> = {
  text: { label: 'Text', color: '#6366f1', bg: '#f0f0ff', border: '#c7d2fe' },
  table: { label: 'Table', color: '#16a34a', bg: '#f0fdf4', border: '#bbf7d0' },
  figure: { label: 'Figure', color: '#ea580c', bg: '#fff7ed', border: '#fed7aa' },
  figure_caption: { label: 'Figure Caption', color: '#c2410c', bg: '#fef3c7', border: '#fde68a' },
  title: { label: 'Title', color: '#7c3aed', bg: '#f5f3ff', border: '#ddd6fe' },
  table_caption: { label: 'Table Caption', color: '#0891b2', bg: '#ecfeff', border: '#a5f3fc' },
  header: { label: 'Header', color: '#6b7280', bg: '#f9fafb', border: '#e5e7eb' },
  footer: { label: 'Footer', color: '#6b7280', bg: '#f9fafb', border: '#e5e7eb' },
  reference: { label: 'Reference', color: '#475569', bg: '#f1f5f9', border: '#cbd5e1' },
  equation: { label: 'Equation', color: '#be185d', bg: '#fdf2f8', border: '#fbcfe8' },
}

export const STRATEGY_HELP: Record<string, { title: string; description: string; effect: string }> = {
  recursive: { title: '递归分块', description: '按段落、换行、句子和词的优先级逐层切分，尽量保持语义完整。', effect: '适合大多数正文、说明书和混合结构文档。' },
  fixed_size: { title: '固定大小分块', description: '按固定字符数切分，并用重叠区域承接上下文。', effect: '块大小稳定，成本和召回数量容易预测。' },
  sentence: { title: '句子分块', description: '识别句子边界，避免从一句话中间截断。', effect: '适合问答、短句密集型内容。' },
  paragraph: { title: '段落分块', description: '以自然段落作为最小切分单元。', effect: '保留作者原有的内容组织结构。' },
  newline: { title: '换行符分割', description: '严格按换行切分，不额外合并文本。', effect: '适合日志、代码和逐行记录。' },
  semantic: { title: '语义分块', description: '在相邻句子主题明显变化的位置建立边界。', effect: '同一主题内容更集中，但计算成本更高。' },
  parent_child: { title: '父子分块', description: '小粒度子块负责精准命中，大粒度父块负责返回完整上下文。', effect: '检索命中子块后返回所属父块，兼顾精度与可读性。' },
  late_chunking: { title: '延迟分块', description: '先保留句子级语义，检索阶段再组合上下文。', effect: '降低预切分造成的语义损失。' },
  sliding_window: { title: '滑动窗口', description: '按固定窗口和较小步长移动，形成连续覆盖。', effect: '边界内容会出现在相邻块中，减少上下文断裂。' },
}

export function getInitialKnowledgeDetailTab(tab: string | null): KnowledgeDetailTab {
  return tab === 'settings' ? 'settings' : 'documents'
}

export function shouldPollKnowledgeDocuments(documents: KnowledgeDocument[]): boolean {
  return documents.some((document) => document.status === 'pending' || document.status === 'processing')
}

export function getContentTypeConfig(contentType?: string): ContentTypeConfig {
  return CONTENT_TYPE_CONFIG[contentType || 'text'] || CONTENT_TYPE_CONFIG.text
}
