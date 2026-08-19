import { apiGet, apiPatch, apiPost, apiPut } from '@/lib/api'
import type { CatalogModelType, CatalogProviderId, ModelCatalog } from '@/lib/model-catalog'

export type ModelConnectionTestPayload = {
  providerId: CatalogProviderId
  modelType: CatalogModelType
  baseUrl: string
  fullUrl: boolean | null
  model: string
  apiKey: string
  thinkingMode: boolean
  modelId: string
}

export const modelSettingsPaths = {
  catalog: '/model/catalog',
  test: '/model/providers/test',
  defaults: '/model/catalog/default',
  enabled: (modelId: string) => `/model/catalog/models/${modelId}/enabled`,
}

export function createDefaultModelPayload(modelId: string, modelType: CatalogModelType) {
  return { modelId, modelType }
}

export function createModelEnabledPayload(enabled: boolean) {
  return { enabled }
}

export function getModelCatalog() {
  return apiGet<{ catalog?: ModelCatalog; error?: string }>(modelSettingsPaths.catalog)
}

export function saveModelCatalog(catalog: ModelCatalog) {
  return apiPut<{ catalog?: ModelCatalog; error?: string }>(modelSettingsPaths.catalog, catalog)
}

export function testModelProvider(payload: ModelConnectionTestPayload) {
  return apiPost<{ ok?: boolean; message?: string; error?: string; thinkingDisabled?: boolean }>(modelSettingsPaths.test, payload)
}

export function updateDefaultModel(modelId: string, modelType: CatalogModelType) {
  return apiPut<{ ok?: boolean; catalog?: ModelCatalog; error?: string }>(modelSettingsPaths.defaults, createDefaultModelPayload(modelId, modelType))
}

export function updateModelEnabled(modelId: string, enabled: boolean) {
  return apiPatch<{ ok?: boolean; enabled?: boolean; catalog?: ModelCatalog; error?: string }>(modelSettingsPaths.enabled(modelId), createModelEnabledPayload(enabled))
}
