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

type BuiltInModelCatalog = {
  source: string
  modelTypes: CatalogModelType[]
  providers: RagflowProviderPreset[]
}

let catalogPromise: Promise<BuiltInModelCatalog> | null = null

/**
 * Loads Qianzhi's checked-in model preset catalog. This is a same-origin
 * application asset shipped with every frontend deployment; it never reads
 * the RAGFlow reference project at runtime.
 */
export function loadBuiltInModelCatalog() {
  if (!catalogPromise) {
    catalogPromise = fetch('/ragflow/model-catalog.json')
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(`加载内置模型目录失败：${response.status}`)
        }
        return response.json() as Promise<BuiltInModelCatalog>
      })
      .catch((error) => {
        catalogPromise = null
        throw error
      })
  }
  return catalogPromise
}

export async function loadProviderModelPresets(providerName: string) {
  const catalog = await loadBuiltInModelCatalog()
  const normalizedName = normalizeProviderName(providerName)
  return catalog.providers.find(provider => normalizeProviderName(provider.name) === normalizedName)?.models || []
}

function normalizeProviderName(value: string) {
  return value.toLowerCase().replace(/[\s._-]+/g, '')
}
