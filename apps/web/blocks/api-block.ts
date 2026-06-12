import type { BlockConfig } from './types'

export const ApiBlock: BlockConfig = {
  type: 'api',
  name: 'API 请求',
  description: '发送 HTTP 请求到外部 API',
  icon: 'globe',
  color: '#ec4899',
  category: 'integration',
  priority: 'P0',
  subBlocks: [
    { id: 'method', title: '方法', type: 'select', value: 'GET', options: [
      { label: 'GET', value: 'GET' },
      { label: 'POST', value: 'POST' },
      { label: 'PUT', value: 'PUT' },
      { label: 'DELETE', value: 'DELETE' },
      { label: 'PATCH', value: 'PATCH' },
    ]},
    { id: 'url', title: 'URL', type: 'input', placeholder: 'https://api.example.com/endpoint' },
    { id: 'headers', title: 'Headers (JSON)', type: 'textarea', placeholder: '{"Content-Type": "application/json"}', rows: 3 },
    { id: 'body', title: 'Body', type: 'textarea', placeholder: '请求体 JSON', rows: 4 },
  ],
  inputs: [{ id: 'input', title: '输入' }],
  outputs: [
    { id: 'response', title: '响应' },
    { id: 'status', title: '状态码' },
  ],
}
