export type ModelProviderId = 'mock' | 'deepseek' | 'openai-compatible'

export type ModelProviderPreset = {
  id: ModelProviderId
  name: string
  description: string
  baseUrl: string
  defaultModel: string
  keyHint: string
}

export type ModelConfig = {
  providerId: ModelProviderId
  baseUrl: string
  model: string
  apiKey: string
  temperature: number
  maxTokens: number
}

export const modelProviderPresets: ModelProviderPreset[] = [
  {
    id: 'mock',
    name: '本地模拟',
    description: '本地模拟输出，不消耗模型额度，适合开发时快速验证。',
    baseUrl: 'local://mock',
    defaultModel: 'mock-deepseek-chat',
    keyHint: '不需要访问密钥'
  },
  {
    id: 'deepseek',
    name: 'DeepSeek',
    description: '当前默认推荐，成本较低，适合首批内容生成和工作流场景。',
    baseUrl: 'https://api.deepseek.com',
    defaultModel: 'deepseek-chat',
    keyHint: 'sk-...'
  },
  {
    id: 'openai-compatible',
    name: '兼容接口',
    description: '用于接入 OpenAI、硅基流动、火山方舟或其他兼容服务。',
    baseUrl: 'https://api.openai.com/v1',
    defaultModel: 'gpt-4o-mini',
    keyHint: 'sk-...'
  }
]

export const defaultModelConfig: ModelConfig = {
  providerId: 'mock',
  baseUrl: 'local://mock',
  model: 'mock-deepseek-chat',
  apiKey: '',
  temperature: 0.7,
  maxTokens: 12000
}

export function getProviderPreset(providerId: ModelProviderId) {
  return modelProviderPresets.find((provider) => provider.id === providerId) ?? modelProviderPresets[0]
}

export function normalizeBaseUrl(baseUrl: string) {
  return baseUrl.trim().replace(/\/+$/, '')
}

export function chatCompletionsUrl(baseUrl: string) {
  const normalized = normalizeBaseUrl(baseUrl)
  return normalized.endsWith('/chat/completions') ? normalized : `${normalized}/chat/completions`
}
