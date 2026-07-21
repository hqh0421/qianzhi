import { useEffect, useMemo, useRef, useState } from 'react'
import { CirclePlus, KeyRound, Search } from 'lucide-react'
import { cloneDefaultModelCatalog, modelTypeLabels, type CatalogModel, type CatalogModelType, type CatalogProvider, type CatalogProviderId, type ModelCatalog } from '@/lib/model-catalog'
import { apiGet, apiPatch, apiPost, apiPut } from '@/lib/api'
import ProviderCard from './provider-card'
import { CredentialConfigModal, CustomProviderModal, ModelConfigModal, type CredentialFormState, type ModelFormState, type ProviderFormState } from './provider-modals'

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
  const [savedAt, setSavedAt] = useState('')
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [modelTypeFilter, setModelTypeFilter] = useState<CatalogModelType | 'all'>('all')
  const [modelForm, setModelForm] = useState<ModelFormState | null>(null)
  const [credentialForm, setCredentialForm] = useState<CredentialFormState | null>(null)
  const [providerForm, setProviderForm] = useState<ProviderFormState | null>(null)
  const [testingModelId, setTestingModelId] = useState('')
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; message: string }>>({})
  const [autoTesting, setAutoTesting] = useState(false)
  const [autoTestTrigger, setAutoTestTrigger] = useState(0)
  const pendingAutoTests = useRef<Array<{ providerId: CatalogProviderId; resultKey: string; modelType: CatalogModelType; baseUrl: string; fullUrl: boolean | null; model: string; apiKey: string }>>([])

  useEffect(() => {
    void loadCatalog()
  }, [])

  // Auto-test after save: process pending tests sequentially
  useEffect(() => {
    if (autoTestTrigger === 0 || pendingAutoTests.current.length === 0) return

    let cancelled = false
    const runNext = async () => {
      setAutoTesting(true)
      while (pendingAutoTests.current.length > 0 && !cancelled) {
        const test = pendingAutoTests.current.shift()!
        setTestingModelId(test.resultKey)
        setError('')
        try {
          const data = await apiPost<{ ok?: boolean; message?: string; error?: string }>('/model/providers/test', {
            providerId: test.providerId,
            modelType: test.modelType,
            baseUrl: test.baseUrl,
            fullUrl: test.fullUrl,
            model: test.model,
            apiKey: test.apiKey,
          })
          if (!data.ok)
            throw new Error(data.error || data.message || '连接测试失败')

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
      if (!cancelled) setAutoTesting(false)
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
      setSavedAt(data.catalog.updatedAt || '')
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
      setSavedAt(data.catalog.updatedAt || '')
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

  function openCustomProvider() {
    setError('')
    setProviderForm({ name: '', id: '', baseUrl: '', fullUrl: false, apiKey: '' })
  }

  async function saveCustomProvider() {
    if (!providerForm)
      return
    const id = providerForm.id.trim().toLowerCase()
    const name = providerForm.name.trim()
    if (!name || !providerForm.baseUrl.trim() || !/^[a-z][a-z0-9_-]{0,63}$/.test(id)) {
      setError('请填写供应商名称和基础 URL，并使用以字母开头的小写供应商标识。')
      return
    }
    if (catalog.providers.some(provider => provider.id === id)) {
      setError('该供应商标识已存在。')
      return
    }
    const provider: CatalogProvider = {
      id,
      name,
      description: '工作区自定义 OpenAI 兼容模型服务。',
      shortLabel: 'API',
      vendor: 'openai-compatible',
      supportedTypes: ['llm', 'text-embedding', 'rerank'],
      credentialBaseUrl: providerForm.baseUrl.trim(),
      credentialFullUrl: providerForm.fullUrl,
      credentialApiKey: providerForm.apiKey.trim(),
      docsUrl: '',
      models: [],
    }
    const nextCatalog = { ...catalog, providers: [provider, ...catalog.providers] }
    if (await persistCatalog(nextCatalog)) {
      setProviderForm(null)
      openAddModel(provider)
    }
  }

  async function removeProvider(provider: CatalogProvider) {
    if (!window.confirm(`删除“${provider.name}”及其全部模型配置？此操作无法恢复。`))
      return
    await persistCatalog({ ...catalog, providers: catalog.providers.filter(item => item.id !== provider.id) })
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
    const autoTestInfos: Array<{ providerId: CatalogProviderId; resultKey: string; modelType: CatalogModelType; baseUrl: string; fullUrl: boolean | null; model: string; apiKey: string }> = []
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
    const target = catalog.providers
      .find(provider => provider.id === providerId)
      ?.models.find(model => model.id === modelId)
    if (!window.confirm(`删除模型“${target?.name || modelId}”？此操作无法恢复。`))
      return
    const nextCatalog = buildNextCatalog(providerId, provider => ({
      ...provider,
      models: provider.models.filter(model => model.id !== modelId),
    }))

    if (await persistCatalog(nextCatalog)) {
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
      const data = await apiPut<{ ok?: boolean; catalog?: ModelCatalog; error?: string }>('/model/catalog/default', { modelId: model.id, modelType: model.type })
      if (!data.ok)
        throw new Error(data.error || '设置默认模型失败')
      if (data.catalog)
        setCatalog(data.catalog)
      if (data.catalog)
        setSavedAt(data.catalog.updatedAt || '')
    }
    catch (err) {
      setError(err instanceof Error ? err.message : '设置默认模型失败')
    }
  }

  async function toggleModel(model: CatalogModel, enabled: boolean) {
    setError('')
    try {
      const data = await apiPatch<{ ok?: boolean; enabled?: boolean; catalog?: ModelCatalog; error?: string }>(`/model/catalog/models/${model.id}/enabled`, { enabled })
      if (!data.ok)
        throw new Error(data.error || '更新模型状态失败')
      if (data.catalog)
        setCatalog(data.catalog)
      if (data.catalog)
        setSavedAt(data.catalog.updatedAt || '')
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
      const data = await apiPost<{ ok?: boolean; message?: string; error?: string }>('/model/providers/test', {
        providerId: provider.id,
        modelType: model.type,
        baseUrl: model.baseUrl || provider.credentialBaseUrl,
        fullUrl: model.fullUrl ?? provider.credentialFullUrl,
        model: model.modelId,
        apiKey: model.apiKey || provider.credentialApiKey,
      })
      if (!data.ok)
        throw new Error(data.error || data.message || '连接测试失败')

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

  const availableProviders = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase()
    return catalog.providers.filter((provider) => {
      const providerHit = !normalizedQuery || [provider.name, provider.description, provider.vendor]
        .some(text => text.toLowerCase().includes(normalizedQuery))
      const modelHit = Boolean(normalizedQuery) && provider.models.some(model =>
        [model.name, model.modelId, modelTypeLabels[model.type]]
          .some(text => text.toLowerCase().includes(normalizedQuery)),
      )
      const typeHit = modelTypeFilter === 'all'
        || provider.supportedTypes.includes(modelTypeFilter)
      return (providerHit || modelHit) && typeHit
    })
  }, [catalog.providers, modelTypeFilter, query])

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
      <header className="providerHeader">
        <div>
          <h1>模型供应商</h1>
          <p>管理供应商、模型和默认运行配置。</p>
        </div>
        <button className="saveButton" onClick={openCustomProvider} type="button">
          <CirclePlus size={16} /> 自定义供应商
        </button>
      </header>

      {loading ? <div className="pageNotice pageLevelNotice">正在读取模型供应商配置...</div> : null}
      {error ? <div className="pageError pageLevelNotice" role="alert">{error}</div> : null}

      <div className="providerWorkspace">
        <div className="providerContent">
          <section className="defaultModelsPanel">
            <div className="regionHead">
              <div>
                <h2>设置默认模型</h2>
                <p>为工作区选择各类任务默认使用的模型。</p>
              </div>
              <span className="syncStatus">
                <span className={saving || autoTesting ? 'syncDot working' : 'syncDot'} />
                {saving ? '正在保存' : autoTesting ? '正在验证连接' : savedAt ? '已同步' : '尚未保存'}
              </span>
            </div>
            <div className="defaultModelForm">
              {defaultModelTypes.map((type) => {
                const options = modelsForType(type)
                return (
                  <label className="defaultModelRow" key={type}>
                    <span>{type === 'llm' ? <b aria-hidden>*</b> : null}{modelTypeLabels[type]}</span>
                    <select
                      aria-label={`默认 ${modelTypeLabels[type]} 模型`}
                      disabled={saving || options.length === 0}
                      onChange={(event) => {
                        const selected = options.find(item => item.model.id === event.target.value)
                        if (selected)
                          void setDefaultModel(selected.model)
                      }}
                      value={defaultModels[type] || ''}
                    >
                      <option value="">{options.length ? '请选择默认模型' : '暂无已启用模型'}</option>
                      {options.map(({ model, provider }) => (
                        <option key={model.id} value={model.id}>{model.name} · {provider.name}</option>
                      ))}
                    </select>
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
                  onRemoveProvider={removeProvider}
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
            <h2>可选供应商</h2>
            <button className="catalogCustomButton" onClick={openCustomProvider} type="button">添加自定义</button>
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
                  {type === 'all' ? '全部' : modelTypeLabels[type]}
                </button>
              ))}
            </div>
          </div>
          <div className="catalogProviderList">
            {!loading && availableProviders.map(provider => (
              <article className="catalogProviderItem" key={provider.id}>
                <div className="catalogProviderTop">
                  <div className={`providerLogo provider-${provider.id}`}>{provider.shortLabel}</div>
                  <div className="availableProviderInfo">
                    <strong>{provider.name}</strong>
                    <span>{provider.models.length ? `${provider.models.length} 个模型已配置` : '尚未配置'}</span>
                  </div>
                  <div className="availableProviderActions">
                    <button aria-label={`配置 ${provider.name} 凭据`} className="iconButton" onClick={() => openCredentials(provider)} title="配置凭据" type="button">
                      <KeyRound size={15} />
                    </button>
                    <button className="compactAddButton" onClick={() => openAddModel(provider)} type="button">
                      <CirclePlus size={14} /> 添加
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
      {providerForm && (
        <CustomProviderModal form={providerForm} onChange={setProviderForm} onClose={() => setProviderForm(null)} onSave={() => void saveCustomProvider()} error={error} saving={saving} />
      )}
    </>
  )
}
