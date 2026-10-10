import { ArrowUpRight, CircleHelp, Plus, Search } from 'lucide-react'
import { modelTypeLabels, type CatalogModel, type CatalogModelType, type CatalogProvider, type ModelCatalog } from '@/lib/model-catalog'
import DefaultModelSelect from '@/features/model-settings/components/default-model-select'
import AgentModelPolicyPanel from '@/features/model-settings/components/agent-model-policy'
import ProviderCard from '@/features/model-settings/components/provider-card'
import ProviderIcon from '@/features/model-settings/components/provider-icon'
import { CredentialConfigModal, DeleteModelConfirmModal, DeleteProviderConfirmModal, ModelConfigModal } from '@/features/model-settings/components/provider-modals'
import type { CredentialFormState, ModelFormState, PendingModelDelete } from '@/features/model-settings/model/model-settings'

type ModelSettingsViewProps = {
  availableProviders: CatalogProvider[]
  catalog: ModelCatalog
  configuredProviders: CatalogProvider[]
  credentialForm: CredentialFormState | null
  defaultModels: Partial<Record<CatalogModelType, string>>
  enabledModels: number
  error: string
  loading: boolean
  modelForm: ModelFormState | null
  modelTypeFilter: CatalogModelType | 'all'
  pendingModelDelete: PendingModelDelete | null
  pendingProviderDelete: CatalogProvider | null
  providerTypeCounts: Record<CatalogModelType | 'all', number>
  query: string
  saving: boolean
  testingModelId: string
  testResults: Record<string, { ok: boolean; message: string }>
  modelsForType: (type: CatalogModelType) => Array<{ model: CatalogModel; provider: CatalogProvider }>
  onAddModel: (provider: CatalogProvider) => void
  onCancelModelDelete: () => void
  onCancelProviderDelete: () => void
  onClearDefaultModel: (type: CatalogModelType) => void
  onConfirmRemoveModel: () => void
  onConfirmRemoveProvider: () => void
  onCredentialFormChange: (form: CredentialFormState | null) => void
  onEditModel: (provider: CatalogProvider, model: CatalogModel) => void
  onManageCredentials: (provider: CatalogProvider) => void
  onModelFormChange: (form: ModelFormState | null) => void
  onModelTypeFilterChange: (type: CatalogModelType | 'all') => void
  onQueryChange: (query: string) => void
  onRemoveModel: (providerId: string, modelId: string) => void
  onRemoveProvider: (provider: CatalogProvider) => void
  onSaveCredentials: () => void
  onSaveModel: () => void
  onSetDefaultModel: (model: CatalogModel) => void
  onTestModel: (provider: CatalogProvider, model: CatalogModel) => void
  onToggleModel: (model: CatalogModel, enabled: boolean) => void
}

const defaultModelTypes = ['llm', 'text-embedding', 'rerank', 'image-generation', 'video-generation', 'tts'] as const

export function ModelSettingsView(props: ModelSettingsViewProps) {
  const {
    availableProviders, catalog, configuredProviders, credentialForm, defaultModels, enabledModels, error, loading,
    modelForm, modelTypeFilter, pendingModelDelete, pendingProviderDelete, providerTypeCounts, query, saving,
    testingModelId, testResults, modelsForType, onAddModel, onCancelModelDelete, onCancelProviderDelete, onClearDefaultModel, onConfirmRemoveModel,
    onConfirmRemoveProvider, onCredentialFormChange, onEditModel, onManageCredentials, onModelFormChange,
    onModelTypeFilterChange, onQueryChange, onRemoveModel, onRemoveProvider, onSaveCredentials, onSaveModel,
    onSetDefaultModel, onTestModel, onToggleModel,
  } = props

  return <>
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
                    onChange={(model) => void onSetDefaultModel(model)}
                    onClear={() => void onClearDefaultModel(type)}
                    options={options}
                    value={defaultModels[type] || ''}
                  />
                </label>
              )
            })}
          </div>
        </section>

        <AgentModelPolicyPanel catalog={catalog} />

        <section className="configuredSection">
          <div className="regionHead configuredHead">
            <div>
              <h2>已配置的模型</h2>
              <p>{configuredProviders.length} 个供应商 · {enabledModels} 个模型已启用</p>
            </div>
          </div>
          <div className="configuredProviderList">
            {!loading && configuredProviders.map((provider) => (
              <ProviderCard
                key={provider.id}
                provider={provider}
                onAddModel={onAddModel}
                onManageCredentials={onManageCredentials}
                onRemoveModel={onRemoveModel}
                onEditModel={onEditModel}
                onTestModel={onTestModel}
                onRemoveProvider={onRemoveProvider}
                onToggleModel={onToggleModel}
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
        <div className="catalogHead"><h2>可选模型</h2></div>
        <div className="providerControls">
          <label className="providerSearch">
            <Search size={16} />
            <input aria-label="搜索可选供应商" value={query} onChange={(event) => onQueryChange(event.target.value)} placeholder="搜索供应商或模型" />
          </label>
          <div className="modelTypeFilters" aria-label="按模型类型筛选" role="group">
            {(['all', 'llm', 'text-embedding', 'rerank', 'image-generation', 'video-generation', 'tts'] as const).map((type) => (
              <button aria-pressed={modelTypeFilter === type} className={modelTypeFilter === type ? 'active' : ''} key={type} onClick={() => onModelTypeFilterChange(type)} type="button">
                {type === 'all' ? 'All' : modelTypeLabels[type]}<span>{providerTypeCounts[type]}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="catalogProviderList">
          {!loading && availableProviders.map((provider) => (
            <article className="catalogProviderItem" key={provider.id} onClick={() => onAddModel(provider)} tabIndex={0} onKeyDown={(event) => {
              if (event.target !== event.currentTarget) return
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                onAddModel(provider)
              }
            }}>
              <div className="catalogProviderTop">
                <div className="providerLogo"><ProviderIcon providerId={provider.id} /></div>
                <div className="availableProviderInfo">
                  <strong>
                    {provider.name}
                    {provider.docsUrl ? <a aria-label={`打开 ${provider.name} 文档`} href={provider.docsUrl} onClick={(event) => event.stopPropagation()} rel="noreferrer" target="_blank"><ArrowUpRight size={14} /></a> : null}
                  </strong>
                  <span>{provider.models.length ? `${provider.models.length} 个模型已配置` : '尚未配置'}</span>
                </div>
                <div className="availableProviderActions">
                  <button className="compactAddButton" onClick={(event) => { event.stopPropagation(); onAddModel(provider) }} type="button"><Plus size={12} /> 添加</button>
                </div>
              </div>
              <div className="catalogTypeRow">
                {provider.supportedTypes.map((type) => <span className="typeChip" key={type}>{modelTypeLabels[type]}</span>)}
              </div>
            </article>
          ))}
          {!loading && availableProviders.length === 0 ? <div className="catalogEmpty">没有匹配的供应商</div> : null}
        </div>
      </aside>
    </div>

    {modelForm ? <ModelConfigModal form={modelForm} providers={catalog.providers} onChange={onModelFormChange} onClose={() => onModelFormChange(null)} onSave={onSaveModel} error={error} saving={saving} /> : null}
    {pendingModelDelete ? <DeleteModelConfirmModal modelName={pendingModelDelete.modelName} providerName={pendingModelDelete.providerName} saving={saving} onCancel={onCancelModelDelete} onConfirm={onConfirmRemoveModel} /> : null}
    {pendingProviderDelete ? <DeleteProviderConfirmModal modelCount={pendingProviderDelete.models.length} providerName={pendingProviderDelete.name} saving={saving} onCancel={onCancelProviderDelete} onConfirm={onConfirmRemoveProvider} /> : null}
    {credentialForm ? <CredentialConfigModal form={credentialForm} providers={catalog.providers} onChange={onCredentialFormChange} onClose={() => onCredentialFormChange(null)} onSave={onSaveCredentials} error={error} saving={saving} /> : null}
  </>
}
