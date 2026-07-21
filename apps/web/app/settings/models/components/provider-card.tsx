import { useState } from 'react'
import { ChevronDown, ChevronUp, CirclePlus, KeyRound, Loader2, Pencil, PlugZap, Star, Trash2 } from 'lucide-react'
import { modelTypeLabels, type CatalogModel, type CatalogModelType, type CatalogProvider, type CatalogProviderId } from '@/lib/model-catalog'

export default function ProviderCard({
  provider,
  onAddModel,
  onManageCredentials,
  onRemoveModel,
  onEditModel,
  onTestModel,
  onRemoveProvider,
  onToggleModel,
  testingModelId,
  testResults,
  modelTypeFilter = 'all',
}: {
  provider: CatalogProvider
  onAddModel: (provider: CatalogProvider) => void
  onManageCredentials: (provider: CatalogProvider) => void
  onRemoveModel: (providerId: CatalogProviderId, modelId: string) => void
  onEditModel: (provider: CatalogProvider, model: CatalogModel) => void
  onTestModel: (provider: CatalogProvider, model: CatalogModel) => void
  onRemoveProvider?: (provider: CatalogProvider) => void
  onToggleModel?: (model: CatalogModel, enabled: boolean) => void
  testingModelId?: string
  testResults?: Record<string, { ok: boolean; message: string }>
  modelTypeFilter?: CatalogModelType | 'all'
}) {
  const [modelsExpanded, setModelsExpanded] = useState(false)
  const visibleModels = modelTypeFilter === 'all'
    ? provider.models
    : provider.models.filter(model => model.type === modelTypeFilter)
  const enabledCount = provider.models.filter(model => model.enabled).length

  return (
    <article className={`providerCard provider-${provider.id}`}>
      <div className="providerCardHead">
        <div className="providerIdentity">
          <div className="providerLogo">{provider.shortLabel}</div>
          <div>
            <div className="providerNameRow">
              <strong>{provider.name}</strong>
              <span className="providerSummary">{enabledCount}/{provider.models.length} 个模型启用</span>
            </div>
            <p>{provider.supportedTypes.map(type => modelTypeLabels[type]).join(' · ')}</p>
          </div>
        </div>
        <div className="providerHeadActions">
          <button className="credentialButton" onClick={() => onManageCredentials(provider)} title="配置供应商级地址和 API Key，模型可直接继承" type="button">
            <KeyRound size={14} />
            供应商凭据
          </button>
          {provider.vendor === 'openai-compatible' && onRemoveProvider ? (
            <button aria-label="删除供应商" className="iconButton danger" onClick={() => onRemoveProvider(provider)} type="button" title="删除供应商及其模型">
              <Trash2 size={15} />
            </button>
          ) : null}
        </div>
      </div>

      <div className="providerStatusBar">
        <span>{visibleModels.length} 个模型</span>
        <div className="modelListControls">
          {visibleModels.length > 0 ? (
            <button aria-expanded={modelsExpanded} className="collapseModelsButton" onClick={() => setModelsExpanded(current => !current)} type="button">
              {modelsExpanded ? '收起模型' : '展开模型'}
              {modelsExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            </button>
          ) : null}
          <button className="addModelButton" onClick={() => onAddModel(provider)} type="button">
            <CirclePlus size={14} />
            添加模型
          </button>
        </div>
      </div>

      {modelsExpanded && visibleModels.length > 0 && (
        <div className="providerModelList">
          {visibleModels.map(model => (
            <div key={model.id} className={`providerModelItem ${model.enabled ? '' : 'disabled'}`}>
              <div className="providerModelMain">
                <div className="providerModelTitleRow">
                  <strong>{model.name}</strong>
                  <span className="typeChip subtle">{modelTypeLabels[model.type]}</span>
                  {model.isDefault && <span className="defaultBadge"><Star size={11} /> 默认</span>}
                  {!model.enabled && <span className="disabledBadge">已停用</span>}
                </div>
                <span>{model.modelId}</span>
                <small>{model.apiKey || model.baseUrl ? '使用独立连接配置' : '继承供应商连接配置'} · {(model.fullUrl ?? provider.credentialFullUrl) ? '完整地址' : '自动补全地址'}</small>
                {testResults?.[model.id] && testingModelId !== model.id ? (
                  <div className={`testFeedback ${testResults[model.id].ok ? 'success' : 'error'}`} role="status">{testResults[model.id].message}</div>
                ) : null}
              </div>
              <div className="providerModelActions">
                {onToggleModel && (
                  <button
                    aria-checked={model.enabled}
                    className={`modelStatusButton ${model.enabled ? 'enabled' : ''}`}
                    onClick={() => onToggleModel(model, !model.enabled)}
                    role="switch"
                    type="button"
                    title={model.enabled ? '停用模型' : '启用模型'}
                  >
                    <span aria-hidden className="modelStatusKnob" />
                    <span className="srOnly">{model.enabled ? '已启用' : '已停用'}</span>
                  </button>
                )}
                <button
                  aria-label={`编辑 ${model.name}`}
                  className="iconButton"
                  onClick={() => onEditModel(provider, model)}
                  title="编辑模型"
                  type="button"
                >
                  <Pencil size={15} />
                </button>
                <button
                  aria-label={`测试 ${model.name} 连接`}
                  className="iconButton"
                  disabled={testingModelId === model.id}
                  onClick={() => onTestModel(provider, model)}
                  title={testingModelId === model.id ? '测试中' : '测试连接'}
                  type="button"
                >
                  {testingModelId === model.id ? <Loader2 size={15} className="spinIcon" /> : <PlugZap size={15} />}
                </button>
                <button aria-label={`删除 ${model.name}`} className="iconButton danger" onClick={() => void onRemoveModel(provider.id, model.id)} title="删除模型" type="button">
                  <Trash2 size={15} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </article>
  )
}
