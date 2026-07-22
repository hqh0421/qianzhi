import type { CatalogModelType } from '@/lib/model-catalog'

export type RagflowModelPreset = {
  name: string
  type: CatalogModelType
  contextWindow: number
  maxTokens: number
  thinkingMode: boolean
  tools: boolean
}

type RagflowProviderPreset = {
  name: string
  models: RagflowModelPreset[]
}

type RagflowModelCatalog = {
  source: string
  modelTypes: CatalogModelType[]
  providers: RagflowProviderPreset[]
}

let catalogPromise: Promise<RagflowModelCatalog> | null = null

export function loadRagflowModelCatalog() {
  if (!catalogPromise) {
    catalogPromise = fetch('/ragflow/model-catalog.json')
      .then(async (response) => {
        if (!response.ok)
          throw new Error(`加载 RAGFlow 模型目录失败：${response.status}`)
        return response.json() as Promise<RagflowModelCatalog>
      })
      .catch((error) => {
        catalogPromise = null
        throw error
      })
  }
  return catalogPromise
}

export async function loadProviderModelPresets(providerName: string) {
  const catalog = await loadRagflowModelCatalog()
  const normalizedName = normalizeFactoryName(providerName)
  return catalog.providers.find(provider => normalizeFactoryName(provider.name) === normalizedName)?.models || []
}

function normalizeFactoryName(value: string) {
  return value.toLowerCase().replace(/[\s._-]+/g, '')
}
