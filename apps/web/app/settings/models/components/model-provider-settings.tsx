import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowUpRight, CircleHelp, Plus, Search } from 'lucide-react'
import { builtInProviderIds, cloneDefaultModelCatalog, modelTypeLabels, type CatalogModel, type CatalogModelType, type CatalogProvider, type CatalogProviderId, type ModelCatalog } from '@/lib/model-catalog'
import { apiGet, apiPatch, apiPost, apiPut } from '@/lib/api'
import { useToastStore } from '@/stores/toast'
import ProviderCard from './provider-card'
import DefaultModelSelect from './default-model-select'
import ProviderIcon from './provider-icon'
import { CredentialConfigModal, DeleteModelConfirmModal, DeleteProviderConfirmModal, ModelConfigModal, type CredentialFormState, type ModelFormState } from './provider-modals'

type PendingModelDelete = { providerId: CatalogProviderId; providerName: string; modelId: string; modelName: string }

function providerConfigured(provider: CatalogProvider) {
  return provider.models.length > 0
}

function createModelId() {
  return `mdl_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

export default function ModelProviderSettings() {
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
          const data = await apiPost<{ ok?: boolean; message?: string; error?: string; thinkingDisabled?: boolean }>('/model/providers/test', {
            providerId: test.providerId,
            modelType: test.modelType,
            baseUrl: test.baseUrl,
            fullUrl: test.fullUrl,
            model: test.model,
            apiKey: test.apiKey,
            thinkingMode: test.thinkingMode,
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
            useToastStore.getState().addToast('info', '该模型不支持 Thinking 模式，已自动关闭')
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
      const data = await apiGet<{ catalog?: ModelCatalog; error?: string }>('/model/catalog')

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
      const data = await apiPut<{ catalog?: ModelCatalog; error?: string }>('/model/catalog', nextCatalog)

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
    return {
      ...catalog,
      providers: catalog.providers.map(provider => provider.id === providerId ? updater(provider) : provider),
    }
  }

  function findProviderForModel(model: CatalogModel) {
    return catalog.providers.find(provider => provider.models.some(item => item.id === model.id))
  }

  async function runModelConnectionTest(provider: CatalogProvider, model: CatalogModel, options: { silent?: boolean } = {}) {
    const resultKey = model.id
    if (!options.silent)
      setTestingModelId(resultKey)
    setError('')

    try {
      const data = await apiPost<{ ok?: boolean; message?: string; error?: string; thinkingDisabled?: boolean }>('/model/providers/test', {
        providerId: provider.id,
        modelType: model.type,
        baseUrl: model.baseUrl || provider.credentialBaseUrl,
        fullUrl: model.fullUrl ?? provider.credentialFullUrl,
        model: model.modelId,
        apiKey: model.apiKey || provider.credentialApiKey,
        thinkingMode: model.thinkingMode,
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
          useToastStore.getState().addToast('info', '该模型不支持 Thinking 模式，已自动关闭')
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
    setModelForm({
      mode: 'create',
      providerId: provider.id,
      name: '',
      modelId: '',
      type: provider.supportedTypes[0],
      baseUrl: provider.credentialBaseUrl,
      fullUrl: provider.credentialFullUrl,
      apiKey: '',
      temperature: 0.7,
      maxTokens: 12000,
      contextWindow: 128000,
      thinkingMode: false,
    })
  }

  function openEditModel(provider: CatalogProvider, model: CatalogModel) {
    setError('')
    setModelForm({
      mode: 'edit',
      modelIdValue: model.id,
      providerId: provider.id,
      name: model.name,
      modelId: model.modelId,
      type: model.type,
      baseUrl: model.baseUrl || provider.credentialBaseUrl,
      fullUrl: model.fullUrl ?? provider.credentialFullUrl,
      apiKey: model.apiKey,
      temperature: model.temperature,
      maxTokens: model.maxTokens,
      contextWindow: model.contextWindow,
      thinkingMode: model.thinkingMode,
    })
  }

  function openCredentials(provider: CatalogProvider) {
    setError('')
    setCredentialForm({
      providerId: provider.id,
      baseUrl: provider.credentialBaseUrl,
      fullUrl: provider.credentialFullUrl,
      apiKey: provider.credentialApiKey,
    })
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

      const data = await apiPut<{ ok?: boolean; catalog?: ModelCatalog; error?: string }>('/model/catalog/default', { modelId: model.id, modelType: model.type })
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
      const data = await apiPut<{ ok?: boolean; catalog?: ModelCatalog; error?: string }>('/model/catalog/default', { modelId: '', modelType })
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

      const data = await apiPatch<{ ok?: boolean; enabled?: boolean; catalog?: ModelCatalog; error?: string }>(`/model/catalog/models/${model.id}/enabled`, { enabled })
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
      const data = await apiPost<{ ok?: boolean; message?: string; error?: string; thinkingDisabled?: boolean }>('/model/providers/test', {
        providerId: provider.id,
        modelType: model.type,
        baseUrl: model.baseUrl || provider.credentialBaseUrl,
        fullUrl: model.fullUrl ?? provider.credentialFullUrl,
        model: model.modelId,
        apiKey: model.apiKey || provider.credentialApiKey,
        thinkingMode: model.thinkingMode,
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
        useToastStore.getState().addToast('info', '该模型不支持 Thinking 模式，已自动关闭')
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
    const normalizedQuery = query.trim().toLowerCase()
    return catalog.providers.filter((provider) => {
      const providerHit = !normalizedQuery || [provider.name, provider.description, provider.vendor]
        .some(text => text.toLowerCase().includes(normalizedQuery))
      const modelHit = Boolean(normalizedQuery) && provider.models.some(model =>
        [model.name, model.modelId, modelTypeLabels[model.type]]
          .some(text => text.toLowerCase().includes(normalizedQuery)),
      )
      return providerHit || modelHit
    })
  }, [catalog.providers, query])
  const availableProviders = useMemo(() => searchedProviders.filter(provider =>
    modelTypeFilter === 'all' || provider.supportedTypes.includes(modelTypeFilter),
  ), [modelTypeFilter, searchedProviders])
  const providerTypeCounts = useMemo(() => ({
    all: searchedProviders.length,
    llm: searchedProviders.filter(provider => provider.supportedTypes.includes('llm')).length,
    'text-embedding': searchedProviders.filter(provider => provider.supportedTypes.includes('text-embedding')).length,
    rerank: searchedProviders.filter(provider => provider.supportedTypes.includes('rerank')).length,
  }), [searchedProviders])

  const configuredProviders = catalog.providers.filter(providerConfigured)
  const enabledModels = catalog.providers.reduce(
    (sum, provider) => sum + provider.models.filter(model => model.enabled).length,
    0,
  )
  const defaultModelTypes = ['llm', 'text-embedding', 'rerank'] as const
  const defaultModels = useMemo(() => {
    const result: Partial<Record<CatalogModelType, string>> = {}
    for (const provider of catalog.providers) {
      for (const model of provider.models) {
        if (model.enabled && model.isDefault)
          result[model.type] = model.id
      }
    }
    return result
  }, [catalog.providers])

  function modelsForType(type: CatalogModelType) {
    return catalog.providers.flatMap(provider => provider.models
      .filter(model => model.enabled && model.type === type)
      .map(model => ({ model, provider })))
  }

  return (
    <>
      {loading ? <div className="pageNotice pageLevelNotice">正在读取模型供应商配置...</div> : null}
      {error ? <div className="pageError pageLevelNotice" role="alert">{error}</div> : null}

      <div className="providerWorkspace">
        <div className="providerContent">
          <section className="defaultModelsPanel">
            <div className="regionHead">
              <div>
                <h2>设置默认模型</h2>
                <p>请在开始工作前完成这些设置。</p>
              </div>
            </div>
            <div className="defaultModelForm">
              {defaultModelTypes.map((type) => {
                const options = modelsForType(type)
                return (
                  <label className="defaultModelRow" key={type}>
                    <span className="defaultModelLabel">
                      {type === 'llm' ? <b aria-hidden>*</b> : null}{modelTypeLabels[type]}
                      <span className="defaultModelHelp" title={`未显式指定模型时，${modelTypeLabels[type]} 任务将使用这里选择的模型。`}>
                        <CircleHelp aria-label={`${modelTypeLabels[type]} 默认模型说明`} size={13} />
                      </span>
                    </span>
                    <DefaultModelSelect
                      ariaLabel={`默认 ${modelTypeLabels[type]} 模型`}
                      allowClear={type !== 'llm'}
                      disabled={saving || options.length === 0}
                      onChange={model => void setDefaultModel(model)}
                      onClear={() => void clearDefaultModel(type)}
                      options={options}
                      value={defaultModels[type] || ''}
                    />
                  </label>
                )
              })}
            </div>
          </section>

          <section className="configuredSection">
            <div className="regionHead configuredHead">
              <div>
                <h2>已配置的模型</h2>
                <p>{configuredProviders.length} 个供应商 · {enabledModels} 个模型已启用</p>
              </div>
            </div>
            <div className="configuredProviderList">
              {!loading && configuredProviders.map(provider => (
                <ProviderCard
                  key={provider.id}
                  provider={provider}
                  onAddModel={openAddModel}
                  onManageCredentials={openCredentials}
                  onRemoveModel={removeModel}
                  onEditModel={openEditModel}
                  onTestModel={testModelConnection}
                  onRemoveProvider={removeProviderInstance}
                  onToggleModel={toggleModel}
                  testingModelId={testingModelId}
                  testResults={testResults}
                />
              ))}
              {!loading && configuredProviders.length === 0 && (
                <div className="emptyConfiguredState">
                  <strong>还没有可用模型</strong>
                  <span>从右侧选择供应商并添加首个模型。</span>
                </div>
              )}
            </div>
          </section>
        </div>

        <aside className="providerCatalog">
          <div className="catalogHead">
            <h2>可选模型</h2>
          </div>
          <div className="providerControls">
            <label className="providerSearch">
              <Search size={16} />
              <input
                aria-label="搜索可选供应商"
                value={query}
                onChange={event => setQuery(event.target.value)}
                placeholder="搜索供应商或模型"
              />
            </label>
            <div className="modelTypeFilters" aria-label="按模型类型筛选" role="group">
              {(['all', 'llm', 'text-embedding', 'rerank'] as const).map(type => (
                <button aria-pressed={modelTypeFilter === type} className={modelTypeFilter === type ? 'active' : ''} key={type} onClick={() => setModelTypeFilter(type)} type="button">
                  {type === 'all' ? 'All' : modelTypeLabels[type]}
                  <span>{providerTypeCounts[type]}</span>
                </button>
              ))}
            </div>
          </div>
          <div className="catalogProviderList">
            {!loading && availableProviders.map(provider => (
              <article className="catalogProviderItem" key={provider.id} onClick={() => openAddModel(provider)} tabIndex={0} onKeyDown={event => {
                if (event.target !== event.currentTarget)
                  return
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  openAddModel(provider)
                }
              }}>
                <div className="catalogProviderTop">
                  <div className="providerLogo"><ProviderIcon providerId={provider.id} /></div>
                  <div className="availableProviderInfo">
                    <strong>
                      {provider.name}
                      {provider.docsUrl ? <a aria-label={`打开 ${provider.name} 文档`} href={provider.docsUrl} onClick={event => event.stopPropagation()} rel="noreferrer" target="_blank"><ArrowUpRight size={14} /></a> : null}
                    </strong>
                    <span>{provider.models.length ? `${provider.models.length} 个模型已配置` : '尚未配置'}</span>
                  </div>
                  <div className="availableProviderActions">
                    <button className="compactAddButton" onClick={event => { event.stopPropagation(); openAddModel(provider) }} type="button">
                      <Plus size={12} /> 添加
                    </button>
                  </div>
                </div>
                <div className="catalogTypeRow">
                  {provider.supportedTypes.map(type => <span className="typeChip" key={type}>{modelTypeLabels[type]}</span>)}
                </div>
              </article>
            ))}
            {!loading && availableProviders.length === 0 ? <div className="catalogEmpty">没有匹配的供应商</div> : null}
          </div>
        </aside>
      </div>

      {modelForm && (
        <ModelConfigModal
          form={modelForm}
          providers={catalog.providers}
          onChange={setModelForm}
          onClose={() => setModelForm(null)}
          onSave={() => void saveModel()}
          error={error}
          saving={saving}
        />
      )}

      {pendingModelDelete && (
        <DeleteModelConfirmModal
          modelName={pendingModelDelete.modelName}
          providerName={pendingModelDelete.providerName}
          saving={saving}
          onCancel={() => !saving && setPendingModelDelete(null)}
          onConfirm={() => void confirmRemoveModel()}
        />
      )}

      {pendingProviderDelete && (
        <DeleteProviderConfirmModal
          modelCount={pendingProviderDelete.models.length}
          providerName={pendingProviderDelete.name}
          saving={saving}
          onCancel={() => !saving && setPendingProviderDelete(null)}
          onConfirm={() => void confirmRemoveProviderInstance()}
        />
      )}

      {credentialForm && (
        <CredentialConfigModal
          form={credentialForm}
          providers={catalog.providers}
          onChange={setCredentialForm}
          onClose={() => setCredentialForm(null)}
          onSave={() => void saveCredentials()}
          error={error}
          saving={saving}
        />
      )}
    </>
  )
}
