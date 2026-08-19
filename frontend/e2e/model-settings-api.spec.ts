import { expect, test } from '@playwright/test'
import { createDefaultModelPayload, createModelEnabledPayload, modelSettingsPaths } from '../features/model-settings/api/model-settings'

test.describe('model settings API contracts', () => {
  test('keeps catalog, provider test and default paths unchanged', () => {
    expect(modelSettingsPaths.catalog).toBe('/model/catalog')
    expect(modelSettingsPaths.test).toBe('/model/providers/test')
    expect(modelSettingsPaths.defaults).toBe('/model/catalog/default')
  })

  test('keeps the enabled model path interpolation unchanged', () => {
    expect(modelSettingsPaths.enabled('model/id')).toBe('/model/catalog/models/model/id/enabled')
  })

  test('keeps default and enabled request bodies unchanged', () => {
    expect(createDefaultModelPayload('model-1', 'llm')).toEqual({ modelId: 'model-1', modelType: 'llm' })
    expect(createDefaultModelPayload('', 'rerank')).toEqual({ modelId: '', modelType: 'rerank' })
    expect(createModelEnabledPayload(false)).toEqual({ enabled: false })
  })
})
