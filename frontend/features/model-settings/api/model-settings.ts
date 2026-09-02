import { apiGet, apiPatch, apiPost, apiPut } from '@/lib/api'
import type { CatalogModelType, CatalogProviderId, ModelCatalog } from '@/lib/model-catalog'
import type { ResourceImpact } from '@/lib/model/resource-impact'

export type ModelConnectionTestPayload = {
  providerId: CatalogProviderId
  modelType: CatalogModelType
  baseUrl: string
  fullUrl: boolean | null
  model: string
  apiKey: string
  thinkingMode: boolean
  multimodalEnabled: boolean
  modelId: string
}

export const modelSettingsPaths = {
  catalog: '/model/catalog',
  test: '/model/providers/test',
  defaults: '/model/catalog/default',
  enabled: (modelId: string) => `/model/catalog/models/${modelId}/enabled`,
  impact: (modelId: string) => `/model/catalog/models/${modelId}/impact`,
}

export function createDefaultModelPayload(modelId: string, modelType: CatalogModelType) {
  return { modelId, modelType }
}

export function createModelEnabledPayload(enabled: boolean, impactHash = '') {
  return impactHash ? { enabled, impactHash } : { enabled }
}

export function getModelCatalog() {
  return apiGet<{ catalog?: ModelCatalog; error?: string }>(modelSettingsPaths.catalog)
}

export function saveModelCatalog(catalog: ModelCatalog) {
  return apiPut<{ catalog?: ModelCatalog; error?: string }>(modelSettingsPaths.catalog, catalog)
}

export function testModelProvider(payload: ModelConnectionTestPayload) {
  return apiPost<{ ok?: boolean; message?: string; error?: string; thinkingDisabled?: boolean; multimodalDisabled?: boolean }>(modelSettingsPaths.test, payload)
}

export function updateDefaultModel(modelId: string, modelType: CatalogModelType) {
  return apiPut<{ ok?: boolean; catalog?: ModelCatalog; error?: string }>(modelSettingsPaths.defaults, createDefaultModelPayload(modelId, modelType))
}

export function getModelImpact(modelId: string) {
  return apiGet<ResourceImpact>(modelSettingsPaths.impact(modelId))
}

export function updateModelEnabled(modelId: string, enabled: boolean, impactHash = '') {
  return apiPatch<{ ok?: boolean; enabled?: boolean; catalog?: ModelCatalog; error?: string }>(modelSettingsPaths.enabled(modelId), createModelEnabledPayload(enabled, impactHash))
}
