import { modelTypeLabels, type CatalogModel, type CatalogModelType, type CatalogProvider, type CatalogProviderId, type ModelCatalog } from '@/lib/model-catalog'

export type ModelFormState = {
  mode: 'create' | 'edit'
  modelIdValue?: string
  providerId: CatalogProviderId
  name: string
  modelId: string
  type: CatalogModelType
  baseUrl: string
  fullUrl: boolean
  apiKey: string
  temperature: number
  maxTokens: number
  contextWindow: number
  thinkingMode: boolean
  multimodalEnabled: boolean
}

export type CredentialFormState = {
  providerId: CatalogProviderId
  baseUrl: string
  fullUrl: boolean
  apiKey: string
}

export type ProviderFormState = {
  name: string
  id: string
  baseUrl: string
  fullUrl: boolean
  apiKey: string
}

export type PendingModelDelete = {
  providerId: CatalogProviderId
  providerName: string
  modelId: string
  modelName: string
}

export function providerConfigured(provider: CatalogProvider) {
  return provider.models.length > 0
}

export function updateCatalogProvider(catalog: ModelCatalog, providerId: CatalogProviderId, updater: (provider: CatalogProvider) => CatalogProvider): ModelCatalog {
  return {
    ...catalog,
    providers: catalog.providers.map((provider) => provider.id === providerId ? updater(provider) : provider),
  }
}

export function findProviderForModel(catalog: ModelCatalog, model: CatalogModel) {
  return catalog.providers.find((provider) => provider.models.some((item) => item.id === model.id))
}

export function createAddModelForm(provider: CatalogProvider): ModelFormState {
  return {
    mode: 'create', providerId: provider.id, name: '', modelId: '', type: provider.supportedTypes[0],
    baseUrl: provider.credentialBaseUrl, fullUrl: provider.credentialFullUrl, apiKey: '', temperature: 0.7,
    maxTokens: 12000, contextWindow: 128000, thinkingMode: false, multimodalEnabled: false,
  }
}

export function createEditModelForm(provider: CatalogProvider, model: CatalogModel): ModelFormState {
  return {
    mode: 'edit', modelIdValue: model.id, providerId: provider.id, name: model.name, modelId: model.modelId,
    type: model.type, baseUrl: model.baseUrl || provider.credentialBaseUrl,
    fullUrl: model.fullUrl ?? provider.credentialFullUrl, apiKey: model.apiKey, temperature: model.temperature,
    maxTokens: model.maxTokens, contextWindow: model.contextWindow, thinkingMode: model.thinkingMode,
    multimodalEnabled: model.multimodalEnabled,
  }
}

export function createCredentialForm(provider: CatalogProvider): CredentialFormState {
  return {
    providerId: provider.id,
    baseUrl: provider.credentialBaseUrl,
    fullUrl: provider.credentialFullUrl,
    apiKey: provider.credentialApiKey,
  }
}

export function searchModelProviders(providers: CatalogProvider[], query: string) {
  const normalizedQuery = query.trim().toLowerCase()
  return providers.filter((provider) => {
    const providerHit = !normalizedQuery || [provider.name, provider.description, provider.vendor]
      .some((text) => text.toLowerCase().includes(normalizedQuery))
    const modelHit = Boolean(normalizedQuery) && provider.models.some((model) =>
      [model.name, model.modelId, modelTypeLabels[model.type]]
        .some((text) => text.toLowerCase().includes(normalizedQuery)),
    )
    return providerHit || modelHit
  })
}

export function filterProvidersByType(providers: CatalogProvider[], modelType: CatalogModelType | 'all') {
  return providers.filter((provider) => modelType === 'all' || provider.supportedTypes.includes(modelType))
}

export function countProviderTypes(providers: CatalogProvider[]) {
  return {
    all: providers.length,
    llm: providers.filter((provider) => provider.supportedTypes.includes('llm')).length,
    'text-embedding': providers.filter((provider) => provider.supportedTypes.includes('text-embedding')).length,
    rerank: providers.filter((provider) => provider.supportedTypes.includes('rerank')).length,
    'image-generation': providers.filter((provider) => provider.supportedTypes.includes('image-generation')).length,
    'video-generation': providers.filter((provider) => provider.supportedTypes.includes('video-generation')).length,
    tts: providers.filter((provider) => provider.supportedTypes.includes('tts')).length,
  }
}

export function countEnabledModels(providers: CatalogProvider[]) {
  return providers.reduce((sum, provider) => sum + provider.models.filter((model) => model.enabled).length, 0)
}

export function getDefaultModels(providers: CatalogProvider[]) {
  const result: Partial<Record<CatalogModelType, string>> = {}
  for (const provider of providers) {
    for (const model of provider.models) {
      if (model.enabled && model.isDefault) result[model.type] = model.id
    }
  }
  return result
}

export function getModelsForType(providers: CatalogProvider[], type: CatalogModelType) {
  return providers.flatMap((provider) => provider.models
    .filter((model) => model.enabled && model.type === type)
    .map((model) => ({ model, provider })))
}
