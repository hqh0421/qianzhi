export type CatalogProviderId = 'openai' | 'anthropic' | 'ollama'

export type CatalogModelType = 'llm' | 'text-embedding' | 'rerank'

export type CatalogModel = {
  id: string
  name: string
  type: CatalogModelType
  modelId: string
  baseUrl: string
  fullUrl?: boolean | null
  apiKey: string
  temperature: number
  maxTokens: number
  contextWindow: number
  dimension?: number | null
  thinkingMode: boolean
  isDefault: boolean
  enabled: boolean
  createdAt: string
}

export type CatalogProvider = {
  id: CatalogProviderId
  name: string
  description: string
  shortLabel: string
  vendor: string
  supportedTypes: CatalogModelType[]
  credentialBaseUrl: string
  credentialFullUrl: boolean
  credentialApiKey: string
  docsUrl: string
  models: CatalogModel[]
}

export type ModelCatalog = {
  providers: CatalogProvider[]
  updatedAt: string
}

export const modelTypeLabels: Record<CatalogModelType, string> = {
  llm: 'LLM',
  'text-embedding': 'Text Embedding',
  rerank: 'Rerank',
}

export const defaultModelCatalog: ModelCatalog = {
  providers: [
    {
      id: 'openai',
      name: 'OpenAI',
      description: '适合通用文本生成与 embedding，默认保留入口。',
      shortLabel: 'O',
      vendor: 'openai',
      supportedTypes: ['llm', 'text-embedding', 'rerank'],
      credentialBaseUrl: 'https://api.openai.com/v1',
      credentialFullUrl: false,
      credentialApiKey: '',
      docsUrl: 'https://platform.openai.com/docs',
      models: [],
    },
    {
      id: 'anthropic',
      name: 'Anthropic',
      description: '适合高质量对话和长上下文场景，默认保留入口。',
      shortLabel: 'A',
      vendor: 'anthropic',
      supportedTypes: ['llm', 'text-embedding', 'rerank'],
      credentialBaseUrl: 'https://api.anthropic.com',
      credentialFullUrl: false,
      credentialApiKey: '',
      docsUrl: 'https://docs.anthropic.com',
      models: [],
    },
    {
      id: 'ollama',
      name: 'Ollama',
      description: '本地模型服务，适合离线或内网部署场景。',
      shortLabel: 'Ol',
      vendor: 'ollama',
      supportedTypes: ['llm', 'text-embedding', 'rerank'],
      credentialBaseUrl: 'http://localhost:11434/v1',
      credentialFullUrl: false,
      credentialApiKey: '',
      docsUrl: 'https://ollama.com/library',
      models: [],
    },
  ],
  updatedAt: '',
}

export function cloneDefaultModelCatalog(): ModelCatalog {
  return JSON.parse(JSON.stringify(defaultModelCatalog)) as ModelCatalog
}

export function mergeModelCatalog(partial: Partial<ModelCatalog> | null | undefined): ModelCatalog {
  const base = cloneDefaultModelCatalog()
  const providerMap = new Map(base.providers.map(provider => [provider.id, provider]))

  for (const provider of partial?.providers || []) {
    const current = providerMap.get(provider.id)
    if (!current)
      continue

    providerMap.set(provider.id, {
      ...current,
      ...provider,
      supportedTypes: provider.supportedTypes?.length ? provider.supportedTypes : current.supportedTypes,
      models: Array.isArray(provider.models) ? provider.models : current.models,
    })
  }

  return {
    providers: Array.from(providerMap.values()),
    updatedAt: partial?.updatedAt || '',
  }
}
