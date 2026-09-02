import { useEffect, useMemo, useRef, useState } from 'react'
import { builtInProviderIds, cloneDefaultModelCatalog, type CatalogModel, type CatalogModelType, type CatalogProvider, type CatalogProviderId, type ModelCatalog } from '@/lib/model-catalog'
import { showModelSettingsInfo } from '@/features/model-settings/store/model-settings-toast-adapter'
import { getModelCatalog, getModelImpact, saveModelCatalog, testModelProvider, updateDefaultModel, updateModelEnabled } from '@/features/model-settings/api/model-settings'
import {
  countEnabledModels,
  countProviderTypes,
  createAddModelForm,
  createCredentialForm,
  createEditModelForm,
  filterProvidersByType,
  findProviderForModel as findCatalogProviderForModel,
  getDefaultModels,
  getModelsForType,
  providerConfigured,
  searchModelProviders,
  updateCatalogProvider,
  type CredentialFormState,
  type ModelFormState,
  type PendingModelDelete,
} from '@/features/model-settings/model/model-settings'

function createModelId() {
  return `mdl_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

export function useModelSettingsController() {
  const [catalog, setCatalog] = useState<ModelCatalog>(cloneDefaultModelCatalog())
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [modelTypeFilter, setModelTypeFilter] = useState<CatalogModelType | 'all'>('all')
  const [modelForm, setModelForm] = useState<ModelFormState | null>(null)
  const [credentialForm, setCredentialForm] = useState<CredentialFormState | null>(null)
  const [pendingModelDelete, setPendingModelDelete] = useState<PendingModelDelete | null>(null)
  const [pendingProviderDelete, setPendingProviderDelete] = useState<CatalogProvider | null>(null)
  const [testingModelId, setTestingModelId] = useState('')
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; message: string }>>({})
  const [autoTestTrigger, setAutoTestTrigger] = useState(0)
  const pendingAutoTests = useRef<Array<{
    providerId: CatalogProviderId
    resultKey: string
    modelType: CatalogModelType
    baseUrl: string
    fullUrl: boolean | null
    model: string
    apiKey: string
    thinkingMode: boolean
    multimodalEnabled: boolean
  }>>([])

  useEffect(() => {
    void loadCatalog()
  }, [])

  // Auto-test after save: process pending tests sequentially
  useEffect(() => {
    if (autoTestTrigger === 0 || pendingAutoTests.current.length === 0) return

    let cancelled = false
    const runNext = async () => {
      while (pendingAutoTests.current.length > 0 && !cancelled) {
        const test = pendingAutoTests.current.shift()!
        setTestingModelId(test.resultKey)
        setError('')
        try {
          const data = await testModelProvider({
            providerId: test.providerId,
            modelType: test.modelType,
            baseUrl: test.baseUrl,
            fullUrl: test.fullUrl,
            model: test.model,
            apiKey: test.apiKey,
            thinkingMode: test.thinkingMode,
            multimodalEnabled: test.multimodalEnabled,
            modelId: test.resultKey,
          })
          if (!data.ok)
            throw new Error(data.error || data.message || '连接测试失败')

          if (data.thinkingDisabled) {
            setCatalog(current => ({
              ...current,
              providers: current.providers.map(provider =>
                provider.id === test.providerId
                  ? {
                      ...provider,
                      models: provider.models.map(model =>
                        model.id === test.resultKey
                          ? { ...model, thinkingMode: false }
                          : model,
                      ),
                    }
                  : provider,
              ),
            }))
            showModelSettingsInfo('该模型不支持 Thinking 模式，已自动关闭')
          }
          if (data.multimodalDisabled) {
            setCatalog(current => ({
              ...current,
              providers: current.providers.map(provider =>
                provider.id === test.providerId
                  ? { ...provider, models: provider.models.map(model => model.id === test.resultKey ? { ...model, multimodalEnabled: false } : model) }
                  : provider,
              ),
            }))
            showModelSettingsInfo('该模型未通过图片输入测试，已自动关闭多模态能力')
          }

          setTestResults(current => ({
            ...current,
            [test.resultKey]: { ok: true, message: `✅ ${data.message || '连接测试通过'}` },
          }))
        }
        catch (err) {
          const message = err instanceof Error ? err.message : '连接测试失败'
          setTestResults(current => ({
            ...current,
            [test.resultKey]: { ok: false, message: ` ${message}` },
          }))
        }
        finally {
          setTestingModelId('')
        }
      }
    }
    void runNext()
    return () => { cancelled = true }
  }, [autoTestTrigger])

  async function loadCatalog() {
    setLoading(true)
    setError('')

    try {
      const data = await getModelCatalog()

      if (!data.catalog)
        throw new Error(data.error || '读取模型供应商配置失败')

      setCatalog(data.catalog)
    }
    catch (err) {
      setError(err instanceof Error ? err.message : '读取模型供应商配置失败')
    }
    finally {
      setLoading(false)
    }
  }

  async function persistCatalog(nextCatalog: ModelCatalog): Promise<ModelCatalog | null> {
    setSaving(true)
    setError('')

    try {
      const data = await saveModelCatalog(nextCatalog)

      if (!data.catalog)
        throw new Error(data.error || '保存模型供应商配置失败')

      setCatalog(data.catalog)
      return data.catalog
    }
    catch (err) {
      setError(err instanceof Error ? err.message : '保存模型供应商配置失败')
      return null
    }
    finally {
      setSaving(false)
    }
  }

  function buildNextCatalog(providerId: CatalogProviderId, updater: (provider: CatalogProvider) => CatalogProvider) {
    return updateCatalogProvider(catalog, providerId, updater)
  }

  function findProviderForModel(model: CatalogModel) {
    return findCatalogProviderForModel(catalog, model)
  }

  async function runModelConnectionTest(provider: CatalogProvider, model: CatalogModel, options: { silent?: boolean } = {}) {
    const resultKey = model.id
    if (!options.silent)
      setTestingModelId(resultKey)
    setError('')

    try {
      const data = await testModelProvider({
        providerId: provider.id,
        modelType: model.type,
        baseUrl: model.baseUrl || provider.credentialBaseUrl,
        fullUrl: model.fullUrl ?? provider.credentialFullUrl,
        model: model.modelId,
        apiKey: model.apiKey || provider.credentialApiKey,
        thinkingMode: model.thinkingMode,
        multimodalEnabled: model.multimodalEnabled,
        modelId: model.id,
      })
      if (!data.ok)
        throw new Error(data.error || data.message || '连接测试失败')

      if (data.thinkingDisabled) {
        setCatalog(current => ({
          ...current,
          providers: current.providers.map(p =>
            p.id === provider.id
              ? {
                  ...p,
                  models: p.models.map(m =>
                    m.id === model.id
                      ? { ...m, thinkingMode: false }
                      : m,
                  ),
                }
              : p,
          ),
        }))
        if (!options.silent)
          showModelSettingsInfo('该模型不支持 Thinking 模式，已自动关闭')
      }
      if (data.multimodalDisabled) {
        setCatalog(current => ({
          ...current,
          providers: current.providers.map(p => p.id === provider.id
            ? { ...p, models: p.models.map(m => m.id === model.id ? { ...m, multimodalEnabled: false } : m) }
            : p),
        }))
        if (!options.silent)
          showModelSettingsInfo('该模型未通过图片输入测试，已自动关闭多模态能力')
      }

      const message = data.message || '连接测试通过。'
      setTestResults(current => ({
        ...current,
        [resultKey]: { ok: true, message },
      }))
      return { ok: true, message }
    }
    catch (err) {
      const message = err instanceof Error ? err.message : '连接测试失败'
      setTestResults(current => ({
        ...current,
        [resultKey]: { ok: false, message },
      }))
      return { ok: false, message }
    }
    finally {
      if (!options.silent)
        setTestingModelId('')
    }
  }

  function removeProviderInstance(provider: CatalogProvider) {
    setPendingProviderDelete(provider)
  }

  async function confirmRemoveProviderInstance() {
    if (!pendingProviderDelete)
      return
    const provider = pendingProviderDelete

    if (!builtInProviderIds.has(provider.id)) {
      if (await persistCatalog({ ...catalog, providers: catalog.providers.filter(item => item.id !== provider.id) }))
        setPendingProviderDelete(null)
      return
    }

    const template = cloneDefaultModelCatalog().providers.find(item => item.id === provider.id)
    const nextCatalog = buildNextCatalog(provider.id, current => ({
      ...current,
      credentialApiKey: '',
      credentialBaseUrl: template?.credentialBaseUrl || '',
      credentialFullUrl: false,
      models: [],
    }))
    if (await persistCatalog(nextCatalog))
      setPendingProviderDelete(null)
  }

  function openAddModel(provider: CatalogProvider) {
    setError('')
    setModelForm(createAddModelForm(provider))
  }

  function openEditModel(provider: CatalogProvider, model: CatalogModel) {
    setError('')
    setModelForm(createEditModelForm(provider, model))
  }

  function openCredentials(provider: CatalogProvider) {
    setError('')
    setCredentialForm(createCredentialForm(provider))
  }

  async function saveCredentials() {
    if (!credentialForm)
      return

    // Capture model info for auto-test before closing modal
    const provider = catalog.providers.find(p => p.id === credentialForm.providerId)
    const autoTestInfos: Array<{
      providerId: CatalogProviderId
      resultKey: string
      modelType: CatalogModelType
      baseUrl: string
      fullUrl: boolean | null
      model: string
      apiKey: string
      thinkingMode: boolean
      multimodalEnabled: boolean
    }> = []
    if (provider) {
      for (const model of provider.models) {
        autoTestInfos.push({
          providerId: credentialForm.providerId,
          resultKey: model.id,
          modelType: model.type,
          baseUrl: model.baseUrl || credentialForm.baseUrl.trim(),
          fullUrl: model.fullUrl ?? credentialForm.fullUrl ?? null,
          model: model.modelId,
          apiKey: model.apiKey || credentialForm.apiKey.trim() || provider.credentialApiKey || '',
          thinkingMode: model.thinkingMode,
          multimodalEnabled: model.multimodalEnabled,
        })
      }
    }

    const nextCatalog = buildNextCatalog(credentialForm.providerId, provider => ({
      ...provider,
      credentialBaseUrl: credentialForm.baseUrl.trim(),
      credentialFullUrl: credentialForm.fullUrl,
      credentialApiKey: credentialForm.apiKey.trim(),
      models: provider.models,
    }))

    const savedCatalog = await persistCatalog(nextCatalog)
    if (savedCatalog)
      setCredentialForm(null)

    // Queue auto-test for all models of this provider after save succeeds
    if (savedCatalog && autoTestInfos.length > 0) {
      pendingAutoTests.current.push(...autoTestInfos)
      setAutoTestTrigger(t => t + 1)
    }
  }

  async function saveModel() {
    if (!modelForm)
      return

    if (!modelForm.name.trim() || !modelForm.modelId.trim() || !modelForm.baseUrl.trim()) {
      setError('模型名称、模型标识和基础 URL 不能为空。')
      return
    }

    // Capture model info for auto-test before closing modal
    const provider = catalog.providers.find(p => p.id === modelForm.providerId)
    const resolvedBaseUrl = modelForm.baseUrl.trim() || provider?.credentialBaseUrl || ''
    const resolvedApiKey = modelForm.apiKey.trim() || provider?.credentialApiKey || ''
    const resolvedFullUrl = modelForm.fullUrl ?? provider?.credentialFullUrl ?? null
    const modelIdentifier = modelForm.modelId.trim()
    const savedModelId = modelForm.mode === 'edit' && modelForm.modelIdValue
      ? modelForm.modelIdValue
      : createModelId()
    const autoTestInfo = {
      providerId: modelForm.providerId,
      resultKey: savedModelId,
      modelType: modelForm.type,
      baseUrl: resolvedBaseUrl,
      fullUrl: resolvedBaseUrl ? resolvedFullUrl : null,
      model: modelIdentifier,
      apiKey: resolvedApiKey,
      thinkingMode: modelForm.thinkingMode,
      multimodalEnabled: modelForm.multimodalEnabled,
    }

    const nextCatalog = buildNextCatalog(modelForm.providerId, (provider) => {
      const submittedBaseUrl = modelForm.baseUrl.trim()
      const inheritsEndpoint = submittedBaseUrl === provider.credentialBaseUrl.trim()
        && modelForm.fullUrl === provider.credentialFullUrl
      const normalizedBaseUrl = inheritsEndpoint ? '' : submittedBaseUrl
      // An opaque mask means this model owns an existing override. Comparing
      // it with the provider mask would incorrectly collapse that override.
      const normalizedApiKey = modelForm.apiKey.trim()
      const normalizedFullUrl = inheritsEndpoint ? null : modelForm.fullUrl

      if (modelForm.mode === 'edit' && modelForm.modelIdValue) {
        return {
          ...provider,
          models: provider.models.map(model =>
            model.id === modelForm.modelIdValue
              ? {
                  ...model,
                  name: modelForm.name.trim(),
                  modelId: modelForm.modelId.trim(),
                  type: modelForm.type,
                  baseUrl: normalizedBaseUrl,
                  fullUrl: normalizedFullUrl,
                  apiKey: normalizedApiKey,
                  temperature: modelForm.temperature,
                  maxTokens: modelForm.maxTokens,
                  contextWindow: modelForm.contextWindow,
                  thinkingMode: modelForm.thinkingMode,
                  multimodalEnabled: modelForm.multimodalEnabled,
                }
              : model,
          ),
        }
      }

      return {
        ...provider,
        models: [
          {
            id: savedModelId,
            name: modelForm.name.trim(),
            modelId: modelForm.modelId.trim(),
            type: modelForm.type,
            baseUrl: normalizedBaseUrl,
            fullUrl: normalizedFullUrl,
            apiKey: normalizedApiKey,
            temperature: modelForm.temperature,
            maxTokens: modelForm.maxTokens,
            contextWindow: modelForm.contextWindow,
            thinkingMode: modelForm.thinkingMode,
            multimodalEnabled: modelForm.multimodalEnabled,
            isDefault: false,
            enabled: true,
            createdAt: new Date().toISOString(),
          },
          ...provider.models,
        ],
      }
    })

    const savedCatalog = await persistCatalog(nextCatalog)
    if (savedCatalog)
      setModelForm(null)

    // Queue auto-test after save succeeds
    if (savedCatalog) {
      const persistedModel = savedCatalog.providers
        .find(item => item.id === modelForm.providerId)
        ?.models.find(item => item.modelId === modelIdentifier && item.type === modelForm.type)
      pendingAutoTests.current.push({
        ...autoTestInfo,
        resultKey: persistedModel?.id || autoTestInfo.resultKey,
      })
      setAutoTestTrigger(t => t + 1)
    }
  }

  async function removeModel(providerId: CatalogProviderId, modelId: string) {
    const provider = catalog.providers.find(item => item.id === providerId)
    const target = provider?.models.find(model => model.id === modelId)
    if (!provider || !target)
      return
    setPendingModelDelete({ providerId, providerName: provider.name, modelId, modelName: target.name || target.modelId })
  }

  async function confirmRemoveModel() {
    if (!pendingModelDelete)
      return
    const { providerId, modelId } = pendingModelDelete
    const nextCatalog = buildNextCatalog(providerId, provider => ({
      ...provider,
      models: provider.models.filter(model => model.id !== modelId),
    }))

    if (await persistCatalog(nextCatalog)) {
      setPendingModelDelete(null)
      setTestResults(current => {
        const next = { ...current }
        delete next[modelId]
        return next
      })
    }
  }

  async function setDefaultModel(model: CatalogModel) {
    setError('')
    try {
      const provider = findProviderForModel(model)
      if (!provider)
        throw new Error('找不到模型所属供应商，请刷新后重试')
      setTestingModelId(model.id)
      const test = await runModelConnectionTest(provider, model, { silent: true })
      setTestingModelId('')
      if (!test.ok)
        throw new Error(`默认模型未更新：${test.message}。请先修改模型配置并重新测试。`)

      const data = await updateDefaultModel(model.id, model.type)
      if (!data.ok)
        throw new Error(data.error || '设置默认模型失败')
      if (data.catalog)
        setCatalog(data.catalog)
    }
    catch (err) {
      setError(err instanceof Error ? err.message : '设置默认模型失败')
    }
  }

  async function clearDefaultModel(modelType: CatalogModelType) {
    setError('')
    try {
      const data = await updateDefaultModel('', modelType)
      if (!data.ok)
        throw new Error(data.error || '清除默认模型失败')
      if (data.catalog)
        setCatalog(data.catalog)
    }
    catch (err) {
      setError(err instanceof Error ? err.message : '清除默认模型失败')
    }
  }

  async function toggleModel(model: CatalogModel, enabled: boolean) {
    setError('')
    try {
      if (enabled) {
        const provider = findProviderForModel(model)
        if (!provider)
          throw new Error('找不到模型所属供应商，请刷新后重试')
        setTestingModelId(model.id)
        const test = await runModelConnectionTest(provider, model, { silent: true })
        setTestingModelId('')
        if (!test.ok)
          throw new Error(`模型未启用：${test.message}。请先修改模型配置并重新测试。`)
      }

      let impactHash = ''
      if (!enabled) {
        const impact = await getModelImpact(model.id)
        impactHash = impact.impactHash
        if (impact.count) {
          const sample = impact.items.slice(0, 5).map(entry => `• ${entry.name}（${entry.type}）`).join('\n')
          const approved = window.confirm(
            `该模型正在被 ${impact.count} 个资源引用，停用后相关工作流、智能体或知识库将无法正常运行。\n\n${sample}${impact.count > 5 ? `\n…另有 ${impact.count - 5} 项` : ''}\n\n确认停用？`,
          )
          if (!approved) return
        }
      }
      const data = await updateModelEnabled(model.id, enabled, impactHash)
      if (!data.ok)
        throw new Error(data.error || '更新模型状态失败')
      if (data.catalog)
        setCatalog(data.catalog)
    }
    catch (err) {
      setError(err instanceof Error ? err.message : '更新模型状态失败')
    }
  }

  async function testModelConnection(provider: CatalogProvider, model: CatalogModel) {
    const resultKey = model.id
    setTestingModelId(resultKey)
    setError('')

    try {
      const data = await testModelProvider({
        providerId: provider.id,
        modelType: model.type,
        baseUrl: model.baseUrl || provider.credentialBaseUrl,
        fullUrl: model.fullUrl ?? provider.credentialFullUrl,
        model: model.modelId,
        apiKey: model.apiKey || provider.credentialApiKey,
        thinkingMode: model.thinkingMode,
        multimodalEnabled: model.multimodalEnabled,
        modelId: model.id,
      })
      if (!data.ok)
        throw new Error(data.error || data.message || '连接测试失败')

      if (data.thinkingDisabled) {
        setCatalog(current => ({
          ...current,
          providers: current.providers.map(p =>
            p.id === provider.id
              ? {
                  ...p,
                  models: p.models.map(m =>
                    m.id === model.id
                      ? { ...m, thinkingMode: false }
                      : m,
                  ),
                }
              : p,
          ),
        }))
        showModelSettingsInfo('该模型不支持 Thinking 模式，已自动关闭')
      }

      setTestResults(current => ({
        ...current,
        [resultKey]: { ok: true, message: data.message || '连接测试通过。' },
      }))
    }
    catch (err) {
      const message = err instanceof Error ? err.message : '连接测试失败'
      setTestResults(current => ({
        ...current,
        [resultKey]: { ok: false, message },
      }))
    }
    finally {
      setTestingModelId('')
    }
  }

  const searchedProviders = useMemo(() => {
    return searchModelProviders(catalog.providers, query)
  }, [catalog.providers, query])
  const availableProviders = useMemo(() => filterProvidersByType(searchedProviders, modelTypeFilter), [modelTypeFilter, searchedProviders])
  const providerTypeCounts = useMemo(() => countProviderTypes(searchedProviders), [searchedProviders])

  const configuredProviders = catalog.providers.filter(providerConfigured)
  const enabledModels = countEnabledModels(catalog.providers)
  const defaultModels = useMemo(() => {
    return getDefaultModels(catalog.providers)
  }, [catalog.providers])

  function modelsForType(type: CatalogModelType) {
    return getModelsForType(catalog.providers, type)
  }

  return {
    availableProviders,
    catalog,
    configuredProviders,
    credentialForm,
    defaultModels,
    enabledModels,
    error,
    loading,
    modelForm,
    modelsForType,
    modelTypeFilter,
    onAddModel: openAddModel,
    onCancelModelDelete: () => !saving && setPendingModelDelete(null),
    onCancelProviderDelete: () => !saving && setPendingProviderDelete(null),
    onClearDefaultModel: (type: CatalogModelType) => void clearDefaultModel(type),
    onConfirmRemoveModel: () => void confirmRemoveModel(),
    onConfirmRemoveProvider: () => void confirmRemoveProviderInstance(),
    onCredentialFormChange: setCredentialForm,
    onEditModel: openEditModel,
    onManageCredentials: openCredentials,
    onModelFormChange: setModelForm,
    onModelTypeFilterChange: setModelTypeFilter,
    onQueryChange: setQuery,
    onRemoveModel: removeModel,
    onRemoveProvider: removeProviderInstance,
    onSaveCredentials: () => void saveCredentials(),
    onSaveModel: () => void saveModel(),
    onSetDefaultModel: (model: CatalogModel) => void setDefaultModel(model),
    onTestModel: testModelConnection,
    onToggleModel: toggleModel,
    pendingModelDelete,
    pendingProviderDelete,
    providerTypeCounts,
    query,
    saving,
    testingModelId,
    testResults,
  }
}
