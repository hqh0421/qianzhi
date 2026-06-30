import { X } from 'lucide-react'
import { modelTypeLabels, type CatalogModelType, type CatalogProvider, type CatalogProviderId } from '@/lib/model-catalog'

export type ModelFormState = {
  mode: 'create' | 'edit'
  modelIdValue?: string
  providerId: CatalogProviderId
  name: string
  modelId: string
  type: CatalogModelType
  baseUrl: string
  fullUrl: boolean
  apiKey: string
  temperature: number
  maxTokens: number
  contextWindow: number
  dimension?: number | null
  thinkingMode: boolean
}

export type CredentialFormState = {
  providerId: CatalogProviderId
  baseUrl: string
  fullUrl: boolean
  apiKey: string
}

export function ModelConfigModal({
  form,
  providers,
  onChange,
  onClose,
  onSave,
}: {
  form: ModelFormState
  providers: CatalogProvider[]
  onChange: (next: ModelFormState) => void
  onClose: () => void
  onSave: () => void
}) {
  const provider = providers.find(item => item.id === form.providerId)
  const urlGuide = getBaseUrlGuide(form.providerId, form.type)

  return (
    <div className="modalOverlay" onClick={onClose}>
      <div className="configModal" onClick={event => event.stopPropagation()}>
        <div className="modalHead">
          <div>
            <h2>{form.mode === 'edit' ? '编辑模型' : '添加模型'}</h2>
            <p>{provider?.name}</p>
          </div>
          <button className="modalClose" onClick={onClose} type="button">
            <X size={18} />
          </button>
        </div>

        <div className="modalBody">
          <label>
            <span>显示名称</span>
            <input
              value={form.name}
              onChange={event => onChange({ ...form, name: event.target.value })}
              placeholder="例如 GPT-4.1"
            />
          </label>
          <label>
            <span>模型标识</span>
            <input
              value={form.modelId}
              onChange={event => onChange({ ...form, modelId: event.target.value })}
              placeholder="例如 gpt-4.1-mini"
            />
          </label>
          <label>
            <span>模型类型</span>
            <select
              value={form.type}
              onChange={event => onChange({ ...form, type: event.target.value as CatalogModelType })}
            >
              {provider?.supportedTypes.map(type => (
                <option key={type} value={type}>{modelTypeLabels[type]}</option>
              ))}
            </select>
          </label>
          <label>
            <span>基础 URL</span>
            <input
              value={form.baseUrl}
              onChange={event => onChange({ ...form, baseUrl: event.target.value })}
              placeholder={urlGuide.placeholder}
            />
            <small className="fieldHint">{urlGuide.hint}</small>
          </label>
          <label className="checkboxField">
            <input
              checked={form.fullUrl}
              onChange={event => onChange({ ...form, fullUrl: event.target.checked })}
              type="checkbox"
            />
            <span>按完整地址请求，不再自动补全路径</span>
          </label>
          <label>
            <span>API Key</span>
            <input
              value={form.apiKey}
              onChange={event => onChange({ ...form, apiKey: event.target.value })}
              placeholder="sk-..."
              type="password"
            />
          </label>

          <div className="paramSection">
            <span className="paramSectionTitle">运行参数</span>
          </div>
          <label>
            <span>温度 (Temperature)</span>
            <input
              type="number"
              min={0}
              max={2}
              step={0.1}
              value={form.temperature}
              onChange={event => onChange({ ...form, temperature: Number(event.target.value) })}
            />
            <small className="fieldHint">控制输出随机性，0 为确定性最高，2 为最高随机性。推荐 0.7。</small>
          </label>
          <label>
            <span>最大输出 Token</span>
            <input
              type="number"
              min={1}
              max={128000}
              step={1000}
              value={form.maxTokens}
              onChange={event => onChange({ ...form, maxTokens: Number(event.target.value) })}
            />
            <small className="fieldHint">模型单次回复的最大 Token 数。</small>
          </label>
          <label>
            <span>上下文窗口 (Context Window)</span>
            <input
              type="number"
              min={1}
              max={10000000}
              step={1000}
              value={form.contextWindow}
              onChange={event => onChange({ ...form, contextWindow: Number(event.target.value) })}
            />
            <small className="fieldHint">模型支持的最大上下文 Token 数，用于运行时预算估算。</small>
          </label>
          {form.type === 'text-embedding' && (
            <label>
              <span>向量维度 (Dimension)</span>
              <input
                type="number"
                min={1}
                max={10000}
                value={form.dimension ?? ''}
                onChange={event => {
                  const val = event.target.value ? Number(event.target.value) : null
                  onChange({ ...form, dimension: val })
                }}
                placeholder="测试连接后自动填充"
              />
              <small className="fieldHint">嵌入模型的向量维度，测试连接后可自动获取。用于向量数据库表结构初始化。</small>
            </label>
          )}
          <label className="checkboxField">
            <input
              checked={form.thinkingMode}
              onChange={event => onChange({ ...form, thinkingMode: event.target.checked })}
              type="checkbox"
            />
            <span>启用 Thinking 模式（思维链推理）</span>
            <small className="fieldHint">启用后模型会进行内部推理再回复，适合复杂推理任务。部分模型（如 Qwen3）会自动启用。</small>
          </label>
        </div>

        <div className="modalFoot">
          <a href={provider?.docsUrl} rel="noreferrer" target="_blank">
            查看接入文档
          </a>
          <div className="modalActions">
            <button className="secondaryButton" onClick={onClose} type="button">取消</button>
            <button className="primaryButton" onClick={onSave} type="button">{form.mode === 'edit' ? '保存修改' : '添加'}</button>
          </div>
        </div>
      </div>
    </div>
  )
}

export function CredentialConfigModal({
  form,
  providers,
  onChange,
  onClose,
  onSave,
}: {
  form: CredentialFormState
  providers: CatalogProvider[]
  onChange: (next: CredentialFormState) => void
  onClose: () => void
  onSave: () => void
}) {
  const provider = providers.find(item => item.id === form.providerId)
  const llmGuide = getBaseUrlGuide(form.providerId, 'llm')
  const embeddingGuide = getBaseUrlGuide(form.providerId, 'text-embedding')
  const rerankGuide = getBaseUrlGuide(form.providerId, 'rerank')

  return (
    <div className="modalOverlay" onClick={onClose}>
      <div className="configModal credentialModal" onClick={event => event.stopPropagation()}>
        <div className="modalHead">
          <div>
            <h2>配置凭据</h2>
            <p>{provider?.name}</p>
          </div>
          <button className="modalClose" onClick={onClose} type="button">
            <X size={18} />
          </button>
        </div>

        <div className="modalBody">
          <label>
            <span>默认基础 URL</span>
            <input
              value={form.baseUrl}
              onChange={event => onChange({ ...form, baseUrl: event.target.value })}
            />
            <small className="fieldHint">
              {`LLM: ${llmGuide.shortHint}  Embedding: ${embeddingGuide.shortHint}  Rerank: ${rerankGuide.shortHint}`}
            </small>
          </label>
          <label className="checkboxField">
            <input
              checked={form.fullUrl}
              onChange={event => onChange({ ...form, fullUrl: event.target.checked })}
              type="checkbox"
            />
            <span>按完整地址请求，不再自动补全路径</span>
          </label>
          <label>
            <span>默认 API Key</span>
            <input
              value={form.apiKey}
              onChange={event => onChange({ ...form, apiKey: event.target.value })}
              placeholder="sk-..."
              type="password"
            />
          </label>
        </div>

        <div className="modalFoot">
          <span className="footTip">新添加的模型会默认继承这里的地址和密钥。</span>
          <div className="modalActions">
            <button className="secondaryButton" onClick={onClose} type="button">取消</button>
            <button className="primaryButton" onClick={onSave} type="button">保存凭据</button>
          </div>
        </div>
      </div>
    </div>
  )
}

function getBaseUrlGuide(providerId: CatalogProviderId, type: CatalogModelType) {
  if (providerId === 'ollama') {
    if (type === 'rerank') {
      return {
        placeholder: '例如 http://localhost:11434/v1',
        hint: '默认写兼容 OpenAI 的根地址到 /v1。若开启完整地址，则这里可以直接写完整重排接口地址。',
        shortHint: '默认写到 /v1；也可切完整地址',
      }
    }
    return {
      placeholder: '例如 http://localhost:11434/v1',
      hint: '默认写兼容 OpenAI 的根地址到 /v1，不要只写到 11434。若开启完整地址，则直接写完整接口地址。',
      shortHint: '默认写到 /v1；也可切完整地址',
    }
  }

  if (providerId === 'openai') {
    if (type === 'rerank') {
      return {
        placeholder: '例如 https://api.openai.com/v1',
        hint: '默认统一写 API 根路径，通常包含 /v1。若开启完整地址，则可以直接写完整 rerank 接口地址。',
        shortHint: '默认写到 /v1；也可切完整地址',
      }
    }
    return {
      placeholder: '例如 https://api.openai.com/v1',
      hint: '默认统一写模型服务根路径，通常包含 /v1。若开启完整地址，则可以直接写完整接口，例如 /chat/completions 或 /embeddings。',
      shortHint: '默认写到 /v1；也可切完整地址',
    }
  }

  if (type === 'llm') {
    return {
      placeholder: '例如 https://your-gateway.example.com/v1',
      hint: '默认按统一根路径处理。若开启完整地址，则直接请求你填的完整 Anthropic 接口地址。',
      shortHint: '默认写根路径；也可切完整地址',
    }
  }

  return {
    placeholder: '例如 https://your-gateway.example.com/v1',
    hint: '默认按统一根路径处理。若开启完整地址，则直接请求你填的完整接口地址。',
    shortHint: '默认写根路径；也可切完整地址',
  }
}
