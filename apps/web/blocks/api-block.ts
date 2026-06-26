import type { BlockConfig } from './types'

/**
 * HTTP 请求节点，对齐 Sim 的 api block。
 * 输出结构：{ status, headers, output }
 */
export const ApiBlock: BlockConfig = {
  type: 'api',
  name: 'API 请求',
  description: '发送 HTTP 请求到外部 API',
  icon: 'globe',
  color: '#ec4899',
  category: 'integration',
  priority: 'P0',
  subBlocks: [
    {
      id: 'method',
      title: '方法',
      type: 'select',
      value: 'GET',
      options: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map((value) => ({
        label: value,
        value,
      })),
    },
    {
      id: 'url',
      title: 'URL',
      type: 'input',
      placeholder: 'https://api.example.com/data',
      required: true,
    },
    {
      id: 'headers',
      title: 'Headers JSON',
      type: 'textarea',
      placeholder: '{"Content-Type": "application/json"}',
      rows: 3,
    },
    {
      id: 'body',
      title: 'Body',
      type: 'textarea',
      placeholder: '{{prev.output}}',
      rows: 4,
    },
    {
      id: 'useInput',
      title: '使用输入内容',
      type: 'switch',
      value: true,
    },
    {
      id: 'cookies',
      title: 'Cookies JSON',
      type: 'textarea',
      placeholder: '{"session": "abc123"}',
      rows: 2,
    },
    {
      id: 'authentication',
      title: '认证方式',
      type: 'select',
      value: 'none',
      options: [
        { label: '无', value: 'none' },
        { label: 'Basic Auth', value: 'basic' },
        { label: 'Bearer Token', value: 'bearer' },
        { label: 'API Key', value: 'api_key' },
      ],
    },
    {
      id: 'authUsername',
      title: '用户名',
      type: 'input',
      placeholder: '仅 Basic Auth 需要',
    },
    {
      id: 'authPassword',
      title: '密码 / Token',
      type: 'input',
      placeholder: 'Basic Auth 密码或 Bearer Token',
    },
    {
      id: 'saveTo',
      title: '保存变量',
      type: 'input',
      placeholder: '可选，保存响应到变量名',
    },
    {
      id: 'output',
      title: '输出内容',
      type: 'select',
      value: 'fullResponse',
      options: [
        { label: '完整响应', value: 'fullResponse' },
        { label: '选中数据', value: 'selectedData' },
        { label: '无', value: 'none' },
      ],
    },
    {
      id: 'timeout',
      title: '超时秒数',
      type: 'number',
      value: 30,
    },
  ],
  inputs: [{ id: 'input', title: '输入' }],
  outputs: [
    { id: 'output', title: '输出' },
    { id: 'status', title: '状态码' },
  ],
}
