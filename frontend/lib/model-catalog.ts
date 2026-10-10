export type CatalogProviderId = string

export type CatalogModelType = 'llm' | 'text-embedding' | 'rerank' | 'image-generation' | 'video-generation' | 'tts'

// Media generation types are configurable now; their execution protocol ships
// with the media generation nodes (AI 影视生产 PRD 期二需求一).
export const mediaModelTypes = ['image-generation', 'video-generation', 'tts'] as const

export type CatalogModel = {
  id: string
  name: string
  type: CatalogModelType
  modelId: string
  baseUrl: string
  fullUrl?: boolean | null
  apiKey: string
  temperature: number
  maxTokens: number
  contextWindow: number
  thinkingMode: boolean
  multimodalEnabled: boolean
  isDefault: boolean
  enabled: boolean
  createdAt: string
}

export type CatalogProvider = {
  id: CatalogProviderId
  name: string
  description: string
  shortLabel: string
  vendor: string
  supportedTypes: CatalogModelType[]
  credentialBaseUrl: string
  credentialFullUrl: boolean
  credentialApiKey: string
  docsUrl: string
  models: CatalogModel[]
}

export type ModelCatalog = {
  providers: CatalogProvider[]
  updatedAt: string
}

export const modelTypeLabels: Record<CatalogModelType, string> = {
  llm: 'LLM',
  'text-embedding': 'Text Embedding',
  rerank: 'Rerank',
  'image-generation': 'Image Generation',
  'video-generation': 'Video Generation',
  tts: 'TTS',
}

type ProviderTemplate = [
  id: string,
  name: string,
  shortLabel: string,
  supportedTypes: CatalogModelType[],
  credentialBaseUrl: string,
  docsUrl: string,
  vendor?: string,
]

// Provider names and capability intersections are aligned with the bundled
// RAGFlow reference. Qianzhi's runtime currently executes LLM, text embedding
// and rerank; media generation types are exposed for pre-configuration only.
const providerTemplates: ProviderTemplate[] = [
  ['openai', 'OpenAI', 'O', ['llm', 'text-embedding', 'image-generation', 'tts'], 'https://api.openai.com/v1', 'https://platform.openai.com/docs', 'openai'],
  ['anthropic', 'Anthropic', 'A', ['llm'], 'https://api.anthropic.com', 'https://docs.anthropic.com', 'anthropic'],
  ['gemini', 'Gemini', 'G', ['llm', 'text-embedding', 'image-generation'], 'https://generativelanguage.googleapis.com/v1beta/openai', 'https://ai.google.dev/gemini-api/docs/openai'],
  ['deepseek', 'DeepSeek', 'D', ['llm'], 'https://api.deepseek.com/v1', 'https://api-docs.deepseek.com'],
  ['moonshot', 'Moonshot', 'M', ['llm'], 'https://api.moonshot.cn/v1', 'https://platform.moonshot.cn/docs'],
  ['fastembed', 'FastEmbed', 'FE', ['text-embedding'], '', 'https://qdrant.github.io/fastembed/'],
  ['builtin', 'Builtin', 'BI', ['text-embedding'], '', 'https://github.com/infiniflow/ragflow'],
  ['tongyi-qianwen', 'Tongyi-Qianwen', 'Q', ['llm', 'text-embedding', 'rerank', 'image-generation', 'tts'], 'https://dashscope.aliyuncs.com/compatible-mode/v1', 'https://help.aliyun.com/zh/model-studio'],
  ['zhipu-ai', 'ZHIPU-AI', 'Z', ['llm', 'text-embedding', 'image-generation', 'video-generation'], 'https://open.bigmodel.cn/api/paas/v4', 'https://open.bigmodel.cn/dev/api'],
  ['xai', 'xAI', 'x', ['llm'], 'https://api.x.ai/v1', 'https://docs.x.ai'],
  ['mistral', 'Mistral', 'Mi', ['llm', 'text-embedding'], 'https://api.mistral.ai/v1', 'https://docs.mistral.ai'],
  ['azure-openai', 'Azure-OpenAI', 'Az', ['llm', 'text-embedding'], '', 'https://learn.microsoft.com/azure/ai-services/openai'],
  ['bedrock', 'Bedrock', 'B', ['llm', 'text-embedding'], '', 'https://docs.aws.amazon.com/bedrock'],
  ['groq', 'Groq', 'Gq', ['llm'], 'https://api.groq.com/openai/v1', 'https://console.groq.com/docs'],
  ['openrouter', 'OpenRouter', 'OR', ['llm'], 'https://openrouter.ai/api/v1', 'https://openrouter.ai/docs'],
  ['localai', 'LocalAI', 'LA', ['llm', 'text-embedding'], 'http://localhost:8080/v1', 'https://localai.io'],
  ['lm-studio', 'LM-Studio', 'LM', ['llm', 'text-embedding'], 'http://localhost:1234/v1', 'https://lmstudio.ai/docs'],
  ['vllm', 'VLLM', 'VL', ['llm', 'text-embedding'], 'http://localhost:8000/v1', 'https://docs.vllm.ai'],
  ['xinference', 'Xinference', 'Xi', ['llm', 'text-embedding', 'rerank'], 'http://localhost:9997/v1', 'https://inference.readthedocs.io'],
  ['modelscope', 'ModelScope', 'MS', ['llm', 'text-embedding', 'rerank'], '', 'https://modelscope.cn/docs'],
  ['volcengine', 'VolcEngine', 'V', ['llm', 'text-embedding', 'image-generation', 'video-generation', 'tts'], 'https://ark.cn-beijing.volces.com/api/v3', 'https://www.volcengine.com/docs/82379'],
  ['baichuan', 'BaiChuan', 'BC', ['llm', 'text-embedding'], '', 'https://platform.baichuan-ai.com/docs'],
  ['jina', 'Jina', 'J', ['text-embedding', 'rerank'], 'https://api.jina.ai/v1', 'https://jina.ai/embeddings'],
  ['minimax', 'MiniMax', 'MM', ['llm', 'video-generation', 'tts'], 'https://api.minimaxi.com/v1', 'https://platform.minimaxi.com/document'],
  ['nvidia', 'NVIDIA', 'N', ['llm', 'text-embedding', 'rerank'], 'https://integrate.api.nvidia.com/v1', 'https://build.nvidia.com/explore/discover'],
  ['cohere', 'Cohere', 'C', ['llm', 'text-embedding', 'rerank'], 'https://api.cohere.com/compatibility/v1', 'https://docs.cohere.com'],
  ['togetherai', 'TogetherAI', 'T', ['llm', 'text-embedding', 'rerank'], 'https://api.together.xyz/v1', 'https://docs.together.ai'],
  ['upstage', 'Upstage', 'U', ['llm', 'text-embedding'], 'https://api.upstage.ai/v1', 'https://console.upstage.ai/docs'],
  ['novitaai', 'NovitaAI', 'Nv', ['llm', 'text-embedding'], 'https://api.novita.ai/openai', 'https://novita.ai/docs'],
  ['siliconflow', 'SILICONFLOW', 'SF', ['llm', 'text-embedding', 'rerank'], 'https://api.siliconflow.cn/v1', 'https://docs.siliconflow.cn'],
  ['siliconflow-intl', 'siliconflow_intl', 'SFI', ['llm', 'text-embedding', 'rerank'], 'https://api.siliconflow.com/v1', 'https://docs.siliconflow.com'],
  ['ppio', 'PPIO', 'P', ['llm'], 'https://api.ppinfra.com/v3/openai', 'https://ppio.com/docs'],
  ['replicate', 'Replicate', 'R', ['llm', 'text-embedding'], 'https://api.replicate.com', 'https://replicate.com/docs'],
  ['tencent-hunyuan', 'Tencent Hunyuan', 'TH', ['llm'], 'https://api.hunyuan.cloud.tencent.com/v1', 'https://cloud.tencent.com/document/product/1729'],
  ['xunfei-spark', 'XunFei Spark', 'XF', ['llm'], '', 'https://www.xfyun.cn/doc/spark'],
  ['baiduyiyan', 'BaiduYiyan', 'BY', ['llm', 'text-embedding'], '', 'https://cloud.baidu.com/doc/WENXINWORKSHOP'],
  ['voyage-ai', 'Voyage AI', 'Vo', ['text-embedding', 'rerank'], 'https://api.voyageai.com/v1', 'https://docs.voyageai.com'],
  ['huggingface', 'HuggingFace', 'HF', ['llm', 'text-embedding', 'rerank'], '', 'https://huggingface.co/docs/api-inference'],
  ['gpustack', 'GPUStack', 'GS', ['llm', 'text-embedding', 'rerank'], '', 'https://docs.gpustack.ai'],
  ['gitee-ai', 'GiteeAI', 'GA', ['llm', 'text-embedding', 'rerank'], 'https://ai.gitee.com/v1', 'https://ai.gitee.com/docs'],
  ['deepinfra', 'DeepInfra', 'DI', ['llm', 'text-embedding'], 'https://api.deepinfra.com/v1/openai', 'https://deepinfra.com/docs'],
  ['ai-302', '302.AI', '302', ['llm', 'text-embedding', 'rerank', 'image-generation', 'video-generation', 'tts'], 'https://api.302.ai/v1', 'https://302.ai'],
  ['cometapi', 'CometAPI', 'Co', ['llm', 'text-embedding'], 'https://api.cometapi.com/v1', 'https://api.cometapi.com/docs'],
  ['deerapi', 'DeerAPI', 'De', ['llm', 'text-embedding'], 'https://api.deerapi.com/v1', 'https://deerapi.com'],
  ['jiekou-ai', 'Jiekou.AI', 'JK', ['llm', 'text-embedding', 'rerank'], 'https://api.jiekou.ai/openai', 'https://jiekou.ai'],
  ['n1n', 'n1n', 'N1', ['llm'], 'https://api.n1n.ai/v1', 'https://n1n.ai'],
  ['longcat', 'LongCat', 'LC', ['llm'], 'https://api.longcat.chat/openai', 'https://longcat.chat'],
  ['tokenpony', 'TokenPony', 'TP', ['llm'], 'https://ragflow.vip-api.tokenpony.cn/v1', 'https://tokenpony.cn'],
  ['stepfun', 'StepFun', 'S', ['llm'], 'https://api.stepfun.com/v1', 'https://platform.stepfun.com/docs'],
  ['astraflow', 'Astraflow', 'As', ['llm', 'text-embedding'], 'https://api-us-ca.umodelverse.ai/v1', 'https://astraflow.ucloud-global.com'],
  ['astraflow-cn', 'Astraflow-CN', 'AC', ['llm', 'text-embedding'], 'https://api.modelverse.cn/v1', 'https://astraflow.ucloud.cn'],
  ['avian', 'Avian', 'Av', ['llm'], '', 'https://avian.io'],
  ['futurmix', 'FuturMix', 'FM', ['llm', 'text-embedding', 'rerank'], 'https://futurmix.ai/v1', 'https://futurmix.ai'],
  ['ragcon', 'RAGcon', 'RC', ['llm', 'text-embedding', 'rerank'], '', 'https://github.com/infiniflow/ragflow'],
  ['xiaomi', 'Xiaomi', 'XM', ['llm'], 'https://api.xiaomimimo.com/v1', 'https://platform.xiaomimimo.com'],
  ['new-api', 'New API', 'NA', ['llm', 'text-embedding', 'rerank', 'image-generation', 'video-generation', 'tts'], '', 'https://github.com/QuantumNous/new-api'],
  ['ollama', 'Ollama', 'Ol', ['llm', 'text-embedding'], 'http://localhost:11434/v1', 'https://ollama.com/library', 'ollama'],
  ['openai-compatible', 'OpenAI-API-Compatible', 'API', ['llm', 'text-embedding', 'rerank', 'image-generation', 'video-generation', 'tts'], '', 'https://platform.openai.com/docs/api-reference'],
  ['perplexity', 'Perplexity', 'Pe', ['text-embedding'], 'https://api.perplexity.ai', 'https://docs.perplexity.ai'],
  ['google-cloud', 'Google Cloud', 'GC', ['llm', 'text-embedding'], '', 'https://cloud.google.com/vertex-ai/generative-ai/docs'],
]

export const builtInProviderIds = new Set(providerTemplates.map(([id]) => id))

export const defaultModelCatalog: ModelCatalog = {
  providers: providerTemplates.map(([id, name, shortLabel, supportedTypes, credentialBaseUrl, docsUrl, vendor]) => ({
    id,
    name,
    description: 'RAGFlow 同步供应商入口；可配置官方 API、兼容网关或私有部署地址。',
    shortLabel,
    vendor: vendor || 'openai-compatible',
    supportedTypes,
    credentialBaseUrl,
    credentialFullUrl: false,
    credentialApiKey: '',
    docsUrl,
    models: [],
  })),
  updatedAt: '',
}

export function cloneDefaultModelCatalog(): ModelCatalog {
  return JSON.parse(JSON.stringify(defaultModelCatalog)) as ModelCatalog
}

export function mergeModelCatalog(partial: Partial<ModelCatalog> | null | undefined): ModelCatalog {
  const base = cloneDefaultModelCatalog()
  const providerMap = new Map(base.providers.map(provider => [provider.id, provider]))

  for (const provider of partial?.providers || []) {
    const current = providerMap.get(provider.id)
    if (!current) {
      providerMap.set(provider.id, provider)
      continue
    }

    providerMap.set(provider.id, {
      ...current,
      ...provider,
      supportedTypes: provider.supportedTypes?.length ? provider.supportedTypes : current.supportedTypes,
      models: Array.isArray(provider.models) ? provider.models : current.models,
    })
  }

  return {
    providers: Array.from(providerMap.values()),
    updatedAt: partial?.updatedAt || '',
  }
}
