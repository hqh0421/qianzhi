'use client'

import { useEffect, useMemo, useState } from 'react'
import { Check, Copy, KeyRound, LoaderCircle, Plus, ShieldCheck, Trash2 } from 'lucide-react'

import { apiDelete, apiGet, apiPost } from '@/lib/api'
import { useToastStore } from '@/stores/toast'

type JsonSchemaProperty = {
  type?: string
  title?: string
  description?: string
  default?: unknown
  enum?: unknown[]
}

type WorkflowRevision = {
  inputSchema?: Record<string, unknown>
  outputSchema?: Record<string, unknown>
}

type ApiKeyItem = {
  id: string
  name: string
  keyPrefix: string
  enabled: boolean
  lastUsedAt: string | null
  createdAt: string
}

type CodeLanguage = 'powershell' | 'cmd' | 'shell' | 'python' | 'javascript'

const codeLanguages: Array<{ id: CodeLanguage; label: string }> = [
  { id: 'powershell', label: 'PowerShell' },
  { id: 'cmd', label: 'Windows CMD' },
  { id: 'shell', label: 'macOS / Linux' },
  { id: 'python', label: 'Python' },
  { id: 'javascript', label: 'JavaScript' },
]

function exampleValue(property: JsonSchemaProperty): unknown {
  if (property.default !== undefined) return property.default
  if (property.enum?.length) return property.enum[0]
  if (property.type === 'number' || property.type === 'integer') return 0
  if (property.type === 'boolean') return true
  if (property.type === 'array') return []
  if (property.type === 'object') return {}
  return property.description || property.title || '示例值'
}

function schemaProperties(schema?: Record<string, unknown>) {
  const properties = schema?.properties
  return properties && typeof properties === 'object'
    ? properties as Record<string, JsonSchemaProperty>
    : {}
}

function schemaRequired(schema?: Record<string, unknown>) {
  return new Set(Array.isArray(schema?.required) ? schema.required.map(String) : [])
}

function formatDate(value: string | null) {
  if (!value) return '尚未调用'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

export function WorkflowApiGuide({
  appEnabled,
  workflowAppId,
  sourceWorkflowId,
  revision,
}: {
  appEnabled: boolean
  workflowAppId: string
  sourceWorkflowId: string
  revision?: WorkflowRevision
}) {
  const [keys, setKeys] = useState<ApiKeyItem[]>([])
  const [loadingKeys, setLoadingKeys] = useState(true)
  const [creating, setCreating] = useState(false)
  const [keyName, setKeyName] = useState('外部平台')
  const [revealedKey, setRevealedKey] = useState('')
  const [language, setLanguage] = useState<CodeLanguage>('powershell')
  const [copied, setCopied] = useState('')

  const endpoint = typeof window === 'undefined'
    ? `/api/v1/external/workflow-apps/${workflowAppId}/run`
    : `${window.location.origin}/api/v1/external/workflow-apps/${workflowAppId}/run`
  const webhookEndpoint = typeof window === 'undefined'
    ? `/api/v1/external/workflow-apps/${workflowAppId}/webhook`
    : `${window.location.origin}/api/v1/external/workflow-apps/${workflowAppId}/webhook`
  const inputProperties = useMemo(() => schemaProperties(revision?.inputSchema), [revision?.inputSchema])
  const required = useMemo(() => schemaRequired(revision?.inputSchema), [revision?.inputSchema])
  const exampleInputs = useMemo(
    () => Object.fromEntries(Object.entries(inputProperties).map(([name, property]) => [name, exampleValue(property)])),
    [inputProperties],
  )
  const requestBody = JSON.stringify({ inputs: exampleInputs }, null, 2)
  const compactRequestBody = JSON.stringify({ inputs: exampleInputs })
  const cmdRequestBody = compactRequestBody.replace(/"/g, '\\"')

  const snippets: Record<CodeLanguage, string> = {
    powershell: `$headers = @{ Authorization = 'Bearer YOUR_API_KEY' }\n$body = @'\n${requestBody}\n'@\n$params = @{\n  Uri = '${endpoint}'\n  Method = 'Post'\n  Headers = $headers\n  ContentType = 'application/json; charset=utf-8'\n  Body = [System.Text.Encoding]::UTF8.GetBytes($body)\n  TimeoutSec = 120\n}\n\nInvoke-RestMethod @params`,
    cmd: `chcp 65001 >NUL\ncurl.exe --request POST "${endpoint}" ^\n  --connect-timeout 10 --max-time 120 ^\n  --header "Authorization: Bearer YOUR_API_KEY" ^\n  --header "Content-Type: application/json; charset=utf-8" ^\n  --data-raw "${cmdRequestBody}"`,
    shell: `curl --request POST '${endpoint}' --connect-timeout 10 --max-time 120 \\\n  --header 'Authorization: Bearer YOUR_API_KEY' \\\n  --header 'Content-Type: application/json; charset=utf-8' \\\n  --data-binary @- <<'JSON'\n${requestBody}\nJSON`,
    python: `import json\nimport requests\n\npayload = json.loads(r'''${requestBody}''')\nresponse = requests.post(\n    '${endpoint}',\n    headers={'Authorization': 'Bearer YOUR_API_KEY'},\n    json=payload,\n    timeout=120,\n)\nresponse.raise_for_status()\nprint(response.json())`,
    javascript: `const response = await fetch('${endpoint}', {\n  method: 'POST',\n  headers: {\n    'Authorization': 'Bearer YOUR_API_KEY',\n    'Content-Type': 'application/json',\n  },\n  body: JSON.stringify(${requestBody.replace(/\n/g, '\n  ')}),\n  signal: AbortSignal.timeout(120000),\n})\n\nif (!response.ok) throw new Error(await response.text())\nconst result = await response.json()\nconsole.log(result)`,
  }

  async function loadKeys() {
    setLoadingKeys(true)
    try {
      const response = await apiGet<{ keys: ApiKeyItem[] }>(`/workflows/${sourceWorkflowId}/tool-publications/api-keys`)
      setKeys(response.keys || [])
    } catch (reason) {
      useToastStore.getState().addToast('error', reason instanceof Error ? reason.message : 'API Key 加载失败')
    } finally {
      setLoadingKeys(false)
    }
  }

  useEffect(() => {
    setRevealedKey('')
    void loadKeys()
  }, [sourceWorkflowId])

  async function createKey() {
    const name = keyName.trim()
    if (!name) {
      useToastStore.getState().addToast('error', '请输入密钥用途名称')
      return
    }
    setCreating(true)
    try {
      const response = await apiPost<{ apiKey: string; key: ApiKeyItem }>(
        `/workflows/${sourceWorkflowId}/tool-publications/api-keys`,
        { name },
      )
      setKeys((current) => [response.key, ...current])
      setRevealedKey(response.apiKey)
      useToastStore.getState().addToast('success', 'API Key 已创建，请立即复制保存')
    } catch (reason) {
      useToastStore.getState().addToast('error', reason instanceof Error ? reason.message : 'API Key 创建失败')
    } finally {
      setCreating(false)
    }
  }

  async function revokeKey(item: ApiKeyItem) {
    if (!window.confirm(`确认撤销“${item.name}”？撤销后外部平台将立即无法调用。`)) return
    try {
      await apiDelete(`/workflows/${sourceWorkflowId}/tool-publications/api-keys/${item.id}`)
      setKeys((current) => current.map((key) => key.id === item.id ? { ...key, enabled: false } : key))
      useToastStore.getState().addToast('success', 'API Key 已撤销')
    } catch (reason) {
      useToastStore.getState().addToast('error', reason instanceof Error ? reason.message : 'API Key 撤销失败')
    }
  }

  async function copy(value: string, label: string) {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(label)
      window.setTimeout(() => setCopied((current) => current === label ? '' : current), 1600)
      useToastStore.getState().addToast('success', '已复制到剪贴板')
    } catch {
      useToastStore.getState().addToast('error', '复制失败，请手动选择文本')
    }
  }

  return (
    <section className="workflowApiGuide">
      <div className={`workflowApiGuideHeading ${appEnabled ? '' : 'stopped'}`}>
        <span><ShieldCheck size={17} /></span>
        <div><strong>外部 API 对接</strong><p>{appEnabled ? '接口已开放，可从业务系统、自动化平台或后端服务直接调用当前发布版本。' : 'API 入口已选中。可先完成密钥和参数对接，启用流程应用后接口才会接受调用。'}</p></div>
        <em>{appEnabled ? '可调用' : '待启用'}</em>
      </div>

      <div className="workflowApiEndpoint">
        <div><span>POST</span><code>{endpoint}</code></div>
        <button onClick={() => void copy(endpoint, 'endpoint')} type="button">{copied === 'endpoint' ? <Check size={14} /> : <Copy size={14} />}复制地址</button>
      </div>

      <div className="workflowApiEndpoint">
        <div><span>WEBHOOK</span><code>{webhookEndpoint}</code></div>
        <button onClick={() => void copy(webhookEndpoint, 'webhook')} type="button">{copied === 'webhook' ? <Check size={14} /> : <Copy size={14} />}复制地址</button>
      </div>
      <p className="workflowApiMuted">Webhook 接收 JSON 对象并触发当前发布版本；发布快照必须包含 Webhook 节点，鉴权与输入校验沿用外部 API。</p>

      <div className="workflowApiAuthNote"><KeyRound size={15} /><p><strong>鉴权方式</strong>在请求头中传入 <code>Authorization: Bearer YOUR_API_KEY</code>，也兼容 <code>X-API-Key</code>。</p></div>

      <div className="workflowApiBlock">
        <div className="workflowApiBlockTitle"><div><strong>1. 创建服务 API Key</strong><p>建议每个外部平台单独创建，便于审计和独立撤销。</p></div></div>
        <div className="workflowApiKeyCreator">
          <input aria-label="API Key 用途名称" maxLength={100} onChange={(event) => setKeyName(event.target.value)} placeholder="例如：OA 审批系统" value={keyName} />
          <button disabled={creating} onClick={() => void createKey()} type="button">{creating ? <LoaderCircle className="spinning" size={14} /> : <Plus size={14} />}创建密钥</button>
        </div>
        {revealedKey ? <div className="workflowApiRevealedKey"><div><strong>请立即复制，此密钥只显示一次</strong><p>关闭详情后无法再次查看，可重新创建并撤销旧密钥。</p></div><code>{revealedKey}</code><button onClick={() => void copy(revealedKey, 'secret')} type="button">{copied === 'secret' ? <Check size={14} /> : <Copy size={14} />}复制密钥</button></div> : null}
        <div className="workflowApiKeyList">
          {loadingKeys ? <p className="workflowApiMuted"><LoaderCircle className="spinning" size={14} />正在加载密钥</p> : null}
          {!loadingKeys && keys.length === 0 ? <p className="workflowApiMuted">还没有服务密钥，创建后即可开始对接。</p> : null}
          {keys.map((item) => <div className="workflowApiKeyRow" key={item.id}><div><strong>{item.name}</strong><code>{item.keyPrefix}••••••••</code></div><p>最近调用：{formatDate(item.lastUsedAt)}</p><span className={item.enabled ? 'enabled' : ''}>{item.enabled ? '可用' : '已撤销'}</span>{item.enabled ? <button aria-label={`撤销 ${item.name}`} onClick={() => void revokeKey(item)} type="button"><Trash2 size={14} /></button> : <i />}</div>)}
        </div>
      </div>

      <div className="workflowApiBlock">
        <div className="workflowApiBlockTitle"><div><strong>2. 确认请求参数</strong><p>所有业务参数都放在 <code>inputs</code> 对象中，字段来自当前发布版本。</p></div></div>
        {Object.keys(inputProperties).length ? <div className="workflowApiSchemaTable"><div className="head"><span>字段</span><span>类型</span><span>必填</span><span>说明 / 示例</span></div>{Object.entries(inputProperties).map(([name, property]) => <div key={name}><code>{name}</code><span>{property.type || 'string'}</span><span>{required.has(name) ? <b>必填</b> : '可选'}</span><p>{property.description || property.title || String(exampleValue(property))}</p></div>)}</div> : <p className="workflowApiMuted">当前发布版本没有定义输入字段，请传入空对象：<code>{'{ "inputs": {} }'}</code></p>}
      </div>

      <div className="workflowApiBlock">
        <div className="workflowApiBlockTitle"><div><strong>3. 复制调用示例</strong><p>选择运行环境，替换 <code>YOUR_API_KEY</code> 后整段复制执行。Windows 默认推荐 PowerShell。</p></div><div className="workflowApiLanguageTabs">{codeLanguages.map((item) => <button className={language === item.id ? 'active' : ''} key={item.id} onClick={() => setLanguage(item.id)} type="button">{item.label}</button>)}</div></div>
        <div className="workflowApiCode"><button onClick={() => void copy(snippets[language], 'snippet')} type="button">{copied === 'snippet' ? <Check size={14} /> : <Copy size={14} />}复制代码</button><pre><code>{snippets[language]}</code></pre></div>
        <details className="workflowApiResponse"><summary>查看成功响应结构</summary><pre><code>{JSON.stringify({ workflowAppId, revisionId: '当前发布版本 ID', runId: '运行记录 ID', status: 'succeeded', outputs: Object.fromEntries(Object.keys(schemaProperties(revision?.outputSchema)).map((name) => [name, '输出值'])) }, null, 2)}</code></pre></details>
      </div>

      <div className="workflowApiStatusHelp"><strong>常见状态码</strong><span><b>401</b>密钥缺失、无效、已撤销或入口已关闭</span><span><b>422</b>输入参数不符合发布契约或流程执行失败</span></div>
    </section>
  )
}
