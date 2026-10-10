import { expect, test } from '@playwright/test'
import type { CatalogModel, CatalogProvider, ModelCatalog } from '../lib/model-catalog'
import {
  countEnabledModels,
  countProviderTypes,
  createAddModelForm,
  createCredentialForm,
  createEditModelForm,
  filterProvidersByType,
  findProviderForModel,
  getDefaultModels,
  getModelsForType,
  searchModelProviders,
  updateCatalogProvider,
} from '../features/model-settings/model/model-settings'

const llm: CatalogModel = {
  id: 'llm-1', name: 'Alpha Chat', type: 'llm', modelId: 'alpha-chat', baseUrl: '', fullUrl: null, apiKey: '',
  temperature: 0.7, maxTokens: 12000, contextWindow: 128000, thinkingMode: false, multimodalEnabled: false,
  isDefault: true, enabled: true, createdAt: 'now',
}
const embedding: CatalogModel = { ...llm, id: 'embed-1', name: 'Vector One', type: 'text-embedding', modelId: 'vector-1', isDefault: false, enabled: false }
const provider: CatalogProvider = {
  id: 'alpha', name: 'Alpha', description: 'Primary gateway', shortLabel: 'A', vendor: 'vendor-a',
  supportedTypes: ['llm', 'text-embedding'], credentialBaseUrl: 'https://alpha.test/v1', credentialFullUrl: false,
  credentialApiKey: 'mask', docsUrl: '', models: [llm, embedding],
}
const rerankProvider: CatalogProvider = {
  ...provider, id: 'beta', name: 'Beta', description: 'Rerank gateway', vendor: 'vendor-b', supportedTypes: ['rerank'], models: [],
}
const catalog: ModelCatalog = { providers: [provider, rerankProvider], updatedAt: 'now' }

test.describe('model settings pure model', () => {
  test('maps create, edit and credential forms without changing fallback semantics', () => {
    expect(createAddModelForm(provider)).toEqual({
      mode: 'create', providerId: 'alpha', name: '', modelId: '', type: 'llm', baseUrl: 'https://alpha.test/v1',
      fullUrl: false, apiKey: '', temperature: 0.7, maxTokens: 12000, contextWindow: 128000, thinkingMode: false,
      multimodalEnabled: false,
    })
    expect(createEditModelForm(provider, llm)).toMatchObject({
      mode: 'edit', modelIdValue: 'llm-1', providerId: 'alpha', name: 'Alpha Chat', baseUrl: 'https://alpha.test/v1', fullUrl: false,
    })
    expect(createCredentialForm(provider)).toEqual({ providerId: 'alpha', baseUrl: 'https://alpha.test/v1', fullUrl: false, apiKey: 'mask' })
  })

  test('searches provider and model fields with the original normalization', () => {
    expect(searchModelProviders(catalog.providers, ' gateway ')).toEqual(catalog.providers)
    expect(searchModelProviders(catalog.providers, 'VECTOR')).toEqual([provider])
    expect(searchModelProviders(catalog.providers, 'text embedding')).toEqual([provider])
    expect(searchModelProviders(catalog.providers, 'missing')).toEqual([])
  })

  test('filters and counts provider capabilities from searched providers', () => {
    expect(filterProvidersByType(catalog.providers, 'all')).toEqual(catalog.providers)
    expect(filterProvidersByType(catalog.providers, 'rerank')).toEqual([rerankProvider])
    expect(countProviderTypes(catalog.providers)).toEqual({
      all: 2, llm: 1, 'text-embedding': 1, rerank: 1,
      'image-generation': 0, 'video-generation': 0, tts: 0,
    })
  })

  test('derives enabled counts, defaults and options in provider order', () => {
    expect(countEnabledModels(catalog.providers)).toBe(1)
    expect(getDefaultModels(catalog.providers)).toEqual({ llm: 'llm-1' })
    expect(getModelsForType(catalog.providers, 'llm')).toEqual([{ model: llm, provider }])
    expect(getModelsForType(catalog.providers, 'text-embedding')).toEqual([])
  })

  test('updates only the selected provider without mutating the source catalog', () => {
    const next = updateCatalogProvider(catalog, 'beta', (item) => ({ ...item, credentialApiKey: 'next' }))
    expect(next.providers[0]).toBe(provider)
    expect(next.providers[1].credentialApiKey).toBe('next')
    expect(catalog.providers[1].credentialApiKey).toBe('mask')
  })

  test('finds model ownership by stable model id', () => {
    expect(findProviderForModel(catalog, { ...llm, name: 'Renamed' })).toBe(provider)
    expect(findProviderForModel(catalog, { ...llm, id: 'missing' })).toBeUndefined()
  })
})
