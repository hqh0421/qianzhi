import { getProviderPresets } from '@/features/model-settings/api/model-settings'
import type { CatalogModelType, CatalogProvider } from '@/lib/model-catalog'

export type RagflowModelPreset = {
  /** 模型标识：选入表单的 modelId（models.dev 的 provider-scoped id）。 */
  name: string
  /** 官方显示名（市场数据提供；内置清单与标识同名）。 */
  displayName?: string
  type: CatalogModelType
  contextWindow: number
  maxTokens: number
  thinkingMode: boolean
  tools: boolean
  /** 支持图片输入（models.dev modalities 推导）。 */
  multimodal?: boolean
  /** 定价：USD / 百万 token（市场数据提供）。 */
  priceInput?: number | null
  priceOutput?: number | null
  knowledgeCutoff?: string
  /** 数据来源：后端同步的 models.dev 市场清单，或打包的内置清单兜底。 */
  source: 'marketplace' | 'builtin'
}

type BuiltInModelCatalog = {
  source: string
  modelTypes: CatalogModelType[]
  providers: Array<{ name: string; models: RagflowModelPreset[] }>
}

let catalogPromise: Promise<BuiltInModelCatalog> | null = null

/**
 * Loads Qianzhi's checked-in fallback model catalog. This is a same-origin
 * application asset; it is only consulted when the backend marketplace
 * catalog (models.dev sync) is unavailable or has no entry for a provider.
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

/**
 * Loads the preset model list for a provider. Primary source is the backend
 * marketplace catalog (models.dev synced automatically); the checked-in
 * RAGFlow snapshot remains as offline fallback.
 */
export async function loadProviderModelPresets(provider: CatalogProvider): Promise<RagflowModelPreset[]> {
  try {
    const result = await getProviderPresets(provider.id)
    const presets = result?.presets?.presets ?? []
    if (presets.length > 0) {
      return presets.map(item => ({
        name: item.modelId,
        displayName: item.name,
        type: item.type,
        contextWindow: item.contextWindow > 0 ? item.contextWindow : 128000,
        maxTokens: item.maxOutputTokens > 0 ? item.maxOutputTokens : 12000,
        thinkingMode: item.thinkingMode,
        tools: item.toolCall,
        multimodal: item.multimodal,
        priceInput: item.priceInput,
        priceOutput: item.priceOutput,
        knowledgeCutoff: item.knowledgeCutoff || undefined,
        source: 'marketplace' as const,
      }))
    }
  } catch {
    // 后端不可用、未同步或该供应商未映射：回退内置清单
  }
  return loadProviderModelPresetsFromBuiltin(provider.name)
}

async function loadProviderModelPresetsFromBuiltin(providerName: string): Promise<RagflowModelPreset[]> {
  const catalog = await loadBuiltInModelCatalog()
  const normalizedName = normalizeProviderName(providerName)
  const models = catalog.providers.find(provider => normalizeProviderName(provider.name) === normalizedName)?.models || []
  return models.map(model => ({ ...model, source: 'builtin' as const }))
}

function normalizeProviderName(value: string) {
  return value.toLowerCase().replace(/[\s._-]+/g, '')
}
