import { CirclePlus, KeyRound, Loader2, Pencil, PlugZap, Star } from 'lucide-react'
import { modelTypeLabels, type CatalogModel, type CatalogModelType, type CatalogProvider, type CatalogProviderId } from '@/lib/model-catalog'

function providerModelCount(provider: CatalogProvider, type: CatalogModelType) {
  return provider.models.filter(model => model.type === type).length
}

export default function ProviderCard({
  provider,
  pending,
  onAddModel,
  onManageCredentials,
  onRemoveModel,
  onEditModel,
  onTestModel,
  onSetDefault,
  testingModelId,
  testResults,
}: {
  provider: CatalogProvider
  pending?: boolean
  onAddModel: (provider: CatalogProvider) => void
  onManageCredentials: (provider: CatalogProvider) => void
  onRemoveModel: (providerId: CatalogProviderId, modelId: string) => void
  onEditModel: (provider: CatalogProvider, model: CatalogModel) => void
  onTestModel: (provider: CatalogProvider, model: CatalogModel) => void
  onSetDefault?: (model: CatalogModel) => void
  testingModelId?: string
  testResults?: Record<string, { ok: boolean; message: string }>
}) {
  const statusText = pending ? '请先配置 API 地址并添加模型。' : `${provider.models.length} 个模型已录入`

  return (
    <article className={`providerCard provider-${provider.id} ${pending ? 'pending' : 'configured'}`}>
      <div className="providerCardHead">
        <div className="providerIdentity">
          <div className="providerLogo">{provider.shortLabel}</div>
          <div>
            <div className="providerNameRow">
              <strong>{provider.name}</strong>
              <span className="providerVendor">{provider.vendor}</span>
            </div>
            <p>{provider.description}</p>
          </div>
        </div>
        <div className="providerHeadActions">
          <button className="credentialButton" onClick={() => onManageCredentials(provider)} type="button">
            <KeyRound size={14} />
            {provider.credentialApiKey ? '管理 API 凭据' : '添加 API 凭据'}
          </button>
        </div>
      </div>

      <div className="providerTypeRow">
        {provider.supportedTypes.map(type => (
          <span key={type} className="typeChip">{modelTypeLabels[type]}</span>
        ))}
      </div>

      <div className="providerStatusBar">
        <span>{statusText}</span>
        <button className="addModelButton" onClick={() => onAddModel(provider)} type="button">
          <CirclePlus size={14} />
          添加模型
        </button>
      </div>

      {provider.models.length > 0 && (
        <div className="providerModelList">
          {provider.models.map(model => (
            <div key={model.id} className="providerModelItem">
              <div className="providerModelMain">
                <div className="providerModelTitleRow">
                  <strong>{model.name}</strong>
                  <span className="typeChip subtle">{modelTypeLabels[model.type]}</span>
                  {model.isDefault && <span className="defaultBadge"><Star size={11} /> 默认</span>}
                </div>
                <span>{model.modelId}</span>
                <small>{model.baseUrl || provider.credentialBaseUrl}</small>
                <div className="inheritHint">{(model.fullUrl ?? provider.credentialFullUrl) ? '完整地址模式' : '根地址补全模式'}</div>
                {!model.apiKey ? <div className="inheritHint">当前继承供应商凭据</div> : null}
                <div className="modelParamRow">
                  <span title="温度">Temp: {model.temperature}</span>
                  <span title="最大输出 Token">MaxTok: {model.maxTokens}</span>
                  <span title="上下文窗口">Ctx: {model.contextWindow}</span>
                  {model.thinkingMode ? <span className="thinkingBadge" title="Thinking 模式已启用">Think</span> : null}
                </div>
                {testResults?.[`${provider.id}:${model.modelId}`] && testingModelId !== `${provider.id}:${model.modelId}` ? (
                  <div className={`testFeedback ${testResults[`${provider.id}:${model.modelId}`].ok ? 'success' : 'error'}`}>{testResults[`${provider.id}:${model.modelId}`].message}</div>
                ) : null}
              </div>
              <div className="providerModelActions">
                {!model.isDefault && onSetDefault && (
                  <button
                    className="setDefaultButton"
                    onClick={() => onSetDefault(model)}
                    type="button"
                    title={`设为 ${modelTypeLabels[model.type]} 默认模型`}
                  >
                    <Star size={14} />
                    设为默认
                  </button>
                )}
                <button
                  className="editModelButton"
                  onClick={() => onEditModel(provider, model)}
                  type="button"
                >
                  <Pencil size={14} />
                  编辑
                </button>
                <button
                  className="testModelButton"
                  disabled={testingModelId === `${provider.id}:${model.modelId}`}
                  onClick={() => onTestModel(provider, model)}
                  type="button"
                >
                  {testingModelId === `${provider.id}:${model.modelId}` ? <Loader2 size={14} className="spinIcon" /> : <PlugZap size={14} />}
                  {testingModelId === `${provider.id}:${model.modelId}` ? '测试中' : '测试连接'}
                </button>
                <button className="removeModelButton" onClick={() => void onRemoveModel(provider.id, model.id)} type="button">
                  删除
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="providerMetaGrid">
        <div>
          <span>LLM</span>
          <strong>{providerModelCount(provider, 'llm')}</strong>
        </div>
        <div>
          <span>Embedding</span>
          <strong>{providerModelCount(provider, 'text-embedding')}</strong>
        </div>
        <div>
          <span>Rerank</span>
          <strong>{providerModelCount(provider, 'rerank')}</strong>
        </div>
      </div>
    </article>
  )
}
