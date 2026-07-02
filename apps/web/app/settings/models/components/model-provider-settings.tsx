import { useEffect, useMemo, useRef, useState } from 'react'
import { Save, Search } from 'lucide-react'
import { cloneDefaultModelCatalog, modelTypeLabels, type CatalogModel, type CatalogModelType, type CatalogProvider, type CatalogProviderId, type ModelCatalog } from '@/lib/model-catalog'
import ProviderCard from './provider-card'
import { CredentialConfigModal, ModelConfigModal, type CredentialFormState, type ModelFormState } from './provider-modals'

const pageHint = '每个模型类型（LLM / Text Embedding / Rerank）可选择一个默认模型，供 Agent、知识库等模块使用。'

function providerConfigured(provider: CatalogProvider) {
  return provider.models.length > 0
}

function createModelId() {
  return `mdl_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

function collapseInheritedValue(value: string, inherited: string) {
  const trimmedValue = value.trim()
  const trimmedInherited = inherited.trim()
  if (!trimmedValue)
    return ''
  return trimmedValue === trimmedInherited ? '' : trimmedValue
}

export default function ModelProviderSettings() {
  const [catalog, setCatalog] = useState<ModelCatalog>(cloneDefaultModelCatalog())
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [savedAt, setSavedAt] = useState('')
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [modelForm, setModelForm] = useState<ModelFormState | null>(null)
  const [credentialForm, setCredentialForm] = useState<CredentialFormState | null>(null)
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
          const response = await fetch('/api/v1/model/providers/test', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              providerId: test.providerId,
              modelType: test.modelType,
              baseUrl: test.baseUrl,
              fullUrl: test.fullUrl,
              model: test.model,
              apiKey: test.apiKey,
            }),
          })
          const data = await response.json() as { ok?: boolean; message?: string; error?: string }
          if (!response.ok || !data.ok)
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
      const response = await fetch('/api/v1/model/catalog', { cache: 'no-store' })
      const data = (await response.json()) as { catalog?: ModelCatalog; error?: string }

      if (!response.ok || !data.catalog)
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

  async function persistCatalog(nextCatalog: ModelCatalog) {
    setSaving(true)
    setError('')

    try {
      const response = await fetch('/api/v1/model/catalog', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(nextCatalog),
      })
      const data = (await response.json()) as { catalog?: ModelCatalog; error?: string }

      if (!response.ok || !data.catalog)
        throw new Error(data.error || '保存模型供应商配置失败')

      setCatalog(data.catalog)
      setSavedAt(data.catalog.updatedAt || '')
    }
    catch (err) {
      setError(err instanceof Error ? err.message : '保存模型供应商配置失败')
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

  function openAddModel(provider: CatalogProvider) {
    setModelForm({
      mode: 'create',
      providerId: provider.id,
      name: '',
      modelId: '',
      type: provider.supportedTypes[0],
      baseUrl: provider.credentialBaseUrl,
      fullUrl: provider.credentialFullUrl,
      apiKey: provider.credentialApiKey,
      temperature: 0.7,
      maxTokens: 80000,
      contextWindow: 128000,
      thinkingMode: false,
    })
  }

  function openEditModel(provider: CatalogProvider, model: CatalogModel) {
    setModelForm({
      mode: 'edit',
      modelIdValue: model.id,
      providerId: provider.id,
      name: model.name,
      modelId: model.modelId,
      type: model.type,
      baseUrl: model.baseUrl || provider.credentialBaseUrl,
      fullUrl: model.fullUrl ?? provider.credentialFullUrl,
      apiKey: model.apiKey || provider.credentialApiKey,
      temperature: model.temperature,
      maxTokens: model.maxTokens,
      contextWindow: model.contextWindow,
      thinkingMode: model.thinkingMode,
    })
  }

  function openCredentials(provider: CatalogProvider) {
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
          resultKey: `${credentialForm.providerId}:${model.modelId}`,
          modelType: model.type,
          baseUrl: credentialForm.baseUrl.trim(),
          fullUrl: credentialForm.fullUrl ?? provider.credentialFullUrl ?? null,
          model: model.modelId,
          apiKey: credentialForm.apiKey.trim() || provider.credentialApiKey || '',
        })
      }
    }

    const nextCatalog = buildNextCatalog(credentialForm.providerId, provider => ({
      ...provider,
      credentialBaseUrl: credentialForm.baseUrl.trim(),
      credentialFullUrl: credentialForm.fullUrl,
      credentialApiKey: credentialForm.apiKey.trim(),
      models: provider.models.map(model => ({
        ...model,
        baseUrl: '',
        fullUrl: null,
        apiKey: '',
      })),
    }))

    setCredentialForm(null)
    await persistCatalog(nextCatalog)

    // Queue auto-test for all models of this provider after save succeeds
    if (autoTestInfos.length > 0) {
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
    const autoTestInfo = {
      providerId: modelForm.providerId,
      resultKey: `${modelForm.providerId}:${modelIdentifier}`,
      modelType: modelForm.type,
      baseUrl: resolvedBaseUrl,
      fullUrl: resolvedBaseUrl ? resolvedFullUrl : null,
      model: modelIdentifier,
      apiKey: resolvedApiKey,
    }

    const nextCatalog = buildNextCatalog(modelForm.providerId, (provider) => {
      const normalizedBaseUrl = collapseInheritedValue(modelForm.baseUrl, provider.credentialBaseUrl)
      const normalizedApiKey = collapseInheritedValue(modelForm.apiKey, provider.credentialApiKey)
      const normalizedFullUrl = normalizedBaseUrl ? modelForm.fullUrl : null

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

      const newModelId = createModelId()
      return {
        ...provider,
        models: [
          {
            id: newModelId,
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

    setModelForm(null)
    await persistCatalog(nextCatalog)

    // Queue auto-test after save succeeds
    if (autoTestInfo.resultKey) {
      pendingAutoTests.current.push(autoTestInfo)
      setAutoTestTrigger(t => t + 1)
    }
  }

  async function removeModel(providerId: CatalogProviderId, modelId: string) {
    const nextCatalog = buildNextCatalog(providerId, provider => ({
      ...provider,
      models: provider.models.filter(model => model.id !== modelId),
    }))

    setTestResults(current => {
      const next = { ...current }
      delete next[modelId]
      return next
    })
    await persistCatalog(nextCatalog)
  }

  async function setDefaultModel(model: CatalogModel) {
    setError('')
    try {
      const response = await fetch('/api/v1/model/catalog/default', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ modelId: model.id, modelType: model.type }),
      })
      const data = (await response.json()) as { ok?: boolean; catalog?: ModelCatalog; error?: string }
      if (!response.ok || !data.ok)
        throw new Error(data.error || '设置默认模型失败')
      if (data.catalog)
        setCatalog(data.catalog)
    }
    catch (err) {
      setError(err instanceof Error ? err.message : '设置默认模型失败')
    }
  }

  async function testModelConnection(provider: CatalogProvider, model: CatalogModel) {
    const resultKey = `${provider.id}:${model.modelId}`
    setTestingModelId(resultKey)
    setError('')

    try {
      const response = await fetch('/api/v1/model/providers/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          providerId: provider.id,
          modelType: model.type,
          baseUrl: model.baseUrl || provider.credentialBaseUrl,
          fullUrl: model.fullUrl ?? provider.credentialFullUrl,
          model: model.modelId,
          apiKey: model.apiKey || provider.credentialApiKey,
        }),
      })
      const data = await response.json() as { ok?: boolean; message?: string; error?: string }
      if (!response.ok || !data.ok)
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

  const filteredProviders = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase()
    if (!normalizedQuery)
      return catalog.providers

    return catalog.providers.filter((provider) => {
      const providerHit = [provider.name, provider.description, provider.vendor]
        .some(text => text.toLowerCase().includes(normalizedQuery))
      const modelHit = provider.models.some(model =>
        [model.name, model.modelId, modelTypeLabels[model.type]]
          .some(text => text.toLowerCase().includes(normalizedQuery)),
      )
      return providerHit || modelHit
    })
  }, [catalog.providers, query])

  const configuredProviders = filteredProviders.filter(providerConfigured)
  const pendingProviders = filteredProviders.filter(provider => !providerConfigured(provider))
  const totalModels = catalog.providers.reduce((sum, provider) => sum + provider.models.length, 0)

  // 收集每种类型的默认模型名称
  const defaultsByType = useMemo(() => {
    const result: Record<string, string> = {}
    for (const provider of catalog.providers) {
      for (const model of provider.models) {
        if (model.isDefault && model.enabled)
          result[model.type] = `${model.name} (${provider.name})`
      }
    }
    return result
  }, [catalog.providers])

  return (
    <>
      <header className="providerHeader">
        <div>
          <span>系统设置</span>
          <h1>模型供应商</h1>
          <p>默认预留 OpenAI、Anthropic、Ollama 三个入口，支持按模型类型录入 LLM、Text Embedding、Rerank。</p>
        </div>
        <div className="headerActions">
          <label className="providerSearch">
            <Search size={16} />
            <input
              value={query}
              onChange={event => setQuery(event.target.value)}
              placeholder="搜索供应商或模型"
            />
          </label>
        </div>
      </header>

      <section className="providerToolbar">
        <article>
          <span>已接入供应商</span>
          <strong>{catalog.providers.filter(providerConfigured).length}</strong>
          <small>按是否添加模型区分配置状态</small>
        </article>
        <article>
          <span>模型条目数</span>
          <strong>{totalModels}</strong>
          <small>当前支持 LLM / Text Embedding / Rerank</small>
        </article>
        <article>
          <span>默认模型</span>
          <strong>
            {(['llm', 'text-embedding', 'rerank'] as const).map(type => (
              <span key={type} style={{ marginRight: 12, fontSize: 13, fontWeight: 500 }}>
                {modelTypeLabels[type]}: {defaultsByType[type] || <em style={{ color: '#9ca3af' }}>未设置</em>}
              </span>
            ))}
          </strong>
          <small>{pageHint}</small>
        </article>
      </section>

      <section className="providerWorkspace">
        <div className="providerMain">
          <div className="sectionHead">
            <strong>模型列表</strong>
            <button className="saveButton" disabled={saving} onClick={() => void persistCatalog(catalog)} type="button">
              <Save size={15} />
              {saving ? '保存中' : '保存页面配置'}
            </button>
          </div>

          {loading ? <div className="pageNotice">正在读取模型供应商配置...</div> : null}
          {error ? <div className="pageError">{error}</div> : null}

          {!loading && configuredProviders.map(provider => (
            <ProviderCard
              key={provider.id}
              provider={provider}
              onAddModel={openAddModel}
              onManageCredentials={openCredentials}
              onRemoveModel={removeModel}
              onEditModel={openEditModel}
              onTestModel={testModelConnection}
              onSetDefault={setDefaultModel}
              testingModelId={testingModelId}
              testResults={testResults}
            />
          ))}

          {!loading && pendingProviders.length > 0 && (
            <>
              <div className="sectionHead waitingHead">
                <strong>待配置</strong>
              </div>
              {pendingProviders.map(provider => (
                <ProviderCard
                  key={provider.id}
                  provider={provider}
                  pending
                  onAddModel={openAddModel}
                  onManageCredentials={openCredentials}
                  onRemoveModel={removeModel}
                  onEditModel={openEditModel}
                  onTestModel={testModelConnection}
                  testingModelId={testingModelId}
                  testResults={testResults}
                />
              ))}
            </>
          )}
        </div>
      </section>

      {modelForm && (
        <ModelConfigModal
          form={modelForm}
          providers={catalog.providers}
          onChange={setModelForm}
          onClose={() => setModelForm(null)}
          onSave={() => void saveModel()}
        />
      )}

      {credentialForm && (
        <CredentialConfigModal
          form={credentialForm}
          providers={catalog.providers}
          onChange={setCredentialForm}
          onClose={() => setCredentialForm(null)}
          onSave={() => void saveCredentials()}
        />
      )}
    </>
  )
}
