export type DataBinding = {
  sourceNodeId: string
  sourceOutput?: string
  targetField: string
}

export interface ToolParamDef {
  id: string
  label: string
  type: 'input' | 'textarea' | 'dropdown' | 'switch'
  placeholder?: string
  options?: { label: string; value: string }[]
  defaultValue?: unknown
}

export type ToolInputSchema = {
  properties?: Record<string, {
    title?: string
    description?: string
    type?: string
    items?: { type?: string }
    enum?: unknown[]
    default?: unknown
  }>
  required?: string[]
}

export type ToolOption = {
  name: string
  label: string
  desc: string
  icon: string
  group: string
  params?: ToolParamDef[]
  inputSchema?: ToolInputSchema
  approval?: boolean
}

export const AVAILABLE_TOOLS: ToolOption[] = [
  { name: 'web_search', label: '网络搜索', desc: '通过 DuckDuckGo 搜索网络内容', icon: '🔍', group: '搜索与浏览', params: [
    { id: 'query', label: '搜索关键词', type: 'input', placeholder: '{{start.query}}', defaultValue: '' },
    { id: 'maxResults', label: '最大结果数', type: 'input', placeholder: '5', defaultValue: '5' },
  ]},
  { name: 'browser', label: '浏览器自动化', desc: '控制浏览器进行网页操作', icon: '🌐', group: '搜索与浏览', params: [
    { id: 'url', label: '目标 URL', type: 'input', placeholder: 'https://example.com' },
    { id: 'action', label: '操作', type: 'dropdown', options: [{ label: '打开页面', value: 'open' }, { label: '提取内容', value: 'extract' }, { label: '截图', value: 'screenshot' }], defaultValue: 'open' },
  ]},
  { name: 'http_request', label: 'HTTP 请求', desc: '发送自定义 HTTP 请求', icon: '🔗', group: '数据与请求', params: [
    { id: 'url', label: 'URL', type: 'input', placeholder: 'https://api.example.com/data' },
    { id: 'method', label: '方法', type: 'dropdown', options: [{ label: 'GET', value: 'GET' }, { label: 'POST', value: 'POST' }, { label: 'PUT', value: 'PUT' }, { label: 'DELETE', value: 'DELETE' }], defaultValue: 'GET' },
    { id: 'headers', label: 'Headers (JSON)', type: 'textarea', placeholder: '{"Content-Type": "application/json"}' },
    { id: 'body', label: 'Body', type: 'textarea', placeholder: '请求体' },
  ]},
  { name: 'knowledge_retrieval', label: '知识库检索', desc: '从知识库中检索相关内容', icon: '📚', group: '数据与请求', params: [
    { id: 'query', label: '检索查询', type: 'input', placeholder: '{{start.query}}' },
    { id: 'topK', label: '返回条数', type: 'input', placeholder: '3', defaultValue: '3' },
  ]},
  { name: 'knowledge_index', label: '知识库索引', desc: '向知识库中写入文档', icon: '📝', group: '数据与请求', params: [
    { id: 'content', label: '文档内容', type: 'textarea', placeholder: '要索引的文本内容' },
    { id: 'metadata', label: '元数据 (JSON)', type: 'textarea', placeholder: '{"source": "workflow"}' },
  ]},
  { name: 'file_read', label: '读取文件', desc: '读取项目 workspace 中的文件', icon: '📄', group: '文件操作', params: [
    { id: 'path', label: '文件路径', type: 'input', placeholder: './data/input.txt' },
  ]},
  { name: 'file_write', label: '写入文件', desc: '向项目 workspace 写入文件', icon: '✏️', group: '文件操作', params: [
    { id: 'path', label: '文件路径', type: 'input', placeholder: './output/result.txt' },
    { id: 'content', label: '文件内容', type: 'textarea', placeholder: '要写入的内容' },
  ]},
  { name: 'file_list', label: '列出文件', desc: '列出目录中的文件', icon: '📋', group: '文件操作', params: [
    { id: 'path', label: '目录路径', type: 'input', placeholder: './data' },
  ]},
  { name: 'file_delete', label: '删除文件', desc: '删除项目 workspace 中的文件', icon: '🗑️', group: '文件操作', params: [
    { id: 'path', label: '文件路径', type: 'input', placeholder: './output/temp.txt' },
  ]},
  { name: 'text_to_image', label: '文本生成图片', desc: '通过 Pollinations 生成图片', icon: '🎨', group: '生成', params: [
    { id: 'prompt', label: '图片描述', type: 'textarea', placeholder: '描述要生成的图片内容' },
  ]},
  { name: 'tts', label: '文本转语音', desc: '通过 MiniMax TTS 将文本转为语音', icon: '🔊', group: '生成', params: [
    { id: 'text', label: '文本内容', type: 'textarea', placeholder: '要转换的文本' },
  ]},
]
