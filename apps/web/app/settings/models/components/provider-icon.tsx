import type { CatalogProviderId } from '@/lib/model-catalog'

const ragflowSvgIcons: Partial<Record<CatalogProviderId, string>> = {
  avian: '/ragflow/model-icons/avian.svg',
  gemini: '/ragflow/model-icons/gemini.svg',
  localai: '/ragflow/model-icons/local-ai.svg',
  stepfun: '/ragflow/model-icons/stepfun.svg',
}

// These keys are copied from RAGFlow's IconMap and public/iconfont.js. Providers
// which RAGFlow itself renders with its generic model icon use the same fallback.
const ragflowSymbolKeys: Partial<Record<CatalogProviderId, string>> = {
  openai: 'openai',
  anthropic: 'anthropic',
  deepseek: 'deepseek',
  moonshot: 'moonshot',
  'tongyi-qianwen': 'tongyi-qianwen',
  'zhipu-ai': 'zhipu',
  xai: 'xai',
  mistral: 'mistral',
  'azure-openai': 'azure',
  bedrock: 'bedrock',
  groq: 'groq-next',
  openrouter: 'open-router',
  'lm-studio': 'lm-studio',
  vllm: 'vllm',
  xinference: 'xinference',
  modelscope: 'modelscope',
  volcengine: 'volcengine',
  baichuan: 'baichuan',
  jina: 'jina',
  minimax: 'MiniMax',
  nvidia: 'nvidia',
  cohere: 'cohere',
  togetherai: 'together-bright',
  upstage: 'upstage',
  novitaai: 'novita-ai',
  siliconflow: 'siliconflow',
  'siliconflow-intl': 'siliconflow',
  builtin: 'builtin',
  ppio: 'ppio',
  replicate: 'replicate',
  'tencent-hunyuan': 'hunyuan',
  'xunfei-spark': 'spark',
  baiduyiyan: 'wenxinyiyan',
  'voyage-ai': 'voyage',
  huggingface: 'huggingface',
  gpustack: 'gpustack',
  'gitee-ai': 'gitee-ai',
  deepinfra: 'deepinfra',
  'ai-302': 'ai302',
  cometapi: 'cometapi',
  deerapi: 'deerapi',
  'jiekou-ai': 'jiekouai-bright',
  longcat: 'longcat-bright',
  tokenpony: 'tokenpony',
  ollama: 'ollama',
  'openai-compatible': 'openai-api',
  perplexity: 'perplexity-bright',
  'fish-audio': 'fish-audio-bright',
  'google-cloud': 'google-cloud',
  'tencent-cloud': 'tencent-cloud',
}

export default function ProviderIcon({ providerId, size = 32 }: { providerId: CatalogProviderId; size?: number }) {
  const svgIcon = ragflowSvgIcons[providerId]

  if (svgIcon) {
    return <img alt="" aria-hidden className="providerIconImage" height={size} src={svgIcon} width={size} />
  }

  const symbolKey = ragflowSymbolKeys[providerId] || 'moxing-default'
  return (
    <svg aria-hidden className="providerIconImage" height={size} viewBox="0 0 1024 1024" width={size}>
      <use href={`#icon-${symbolKey}`} />
    </svg>
  )
}
