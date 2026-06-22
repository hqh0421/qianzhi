'use client'

import Link from 'next/link'
import { FormEvent, useEffect, useState } from 'react'
import {
  ArrowLeft,
  Bot,
  CheckCircle2,
  Database,
  Eye,
  EyeOff,
  Files,
  HelpCircle,
  Home,
  KeyRound,
  Logs,
  Save,
  Search,
  Server,
  Settings,
  SlidersHorizontal,
  Table2,
  TestTube2,
  Wrench
} from 'lucide-react'
import {
  defaultModelConfig,
  getProviderPreset,
  ModelConfig,
  ModelProviderId,
  modelProviderPresets
} from '@/lib/model-config'
import { publicApiUrl } from '@/lib/api-config'
import './page.css'

export default function ModelSettingsPage() {
  const [config, setConfig] = useState<ModelConfig>(defaultModelConfig)
  const [savedConfig, setSavedConfig] = useState<ModelConfig>(defaultModelConfig)
  const [showKey, setShowKey] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testMessage, setTestMessage] = useState('')
  const [testError, setTestError] = useState('')

  const activePreset = getProviderPreset(config.providerId)

  useEffect(() => {
    void loadConfig()
  }, [])

  async function loadConfig() {
    setLoading(true)
    setTestError('')

    try {
      const response = await fetch(publicApiUrl('/model/config'), { cache: 'no-store' })
      const data = (await response.json()) as { config?: ModelConfig; error?: string }

      if (!response.ok || !data.config) {
        throw new Error(data.error || '读取模型配置失败')
      }

      const nextConfig = { ...defaultModelConfig, ...data.config }
      setConfig(nextConfig)
      setSavedConfig(nextConfig)
    } catch (error) {
      setTestError(error instanceof Error ? error.message : '读取模型配置失败')
    } finally {
      setLoading(false)
    }
  }

  function updateConfig(next: Partial<ModelConfig>) {
    setConfig((current) => ({ ...current, ...next }))
    setSaved(false)
    setTestMessage('')
    setTestError('')
  }

  function selectProvider(providerId: ModelProviderId) {
    if (savedConfig.providerId === providerId) {
      setConfig(savedConfig)
      setSaved(true)
      setTestMessage('')
      setTestError('')
      return
    }

    const preset = getProviderPreset(providerId)
    updateConfig({
      providerId,
      baseUrl: preset.baseUrl,
      model: preset.defaultModel,
      apiKey: providerId === 'mock' ? '' : config.apiKey
    })
  }

  async function saveConfig(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setSaved(false)
    setTestError('')
    setTestMessage('')

    try {
      const response = await fetch(publicApiUrl('/model/config'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config)
      })
      const data = (await response.json()) as { config?: ModelConfig; error?: string }

      if (!response.ok || !data.config) {
        throw new Error(data.error || '保存模型配置失败')
      }

      const nextConfig = { ...defaultModelConfig, ...data.config }
      setConfig(nextConfig)
      setSavedConfig(nextConfig)
      setSaved(true)
    } catch (error) {
      setTestError(error instanceof Error ? error.message : '保存模型配置失败')
    } finally {
      setSaving(false)
    }
  }

  async function testConnection() {
    setTesting(true)
    setTestMessage('')
    setTestError('')

    try {
      const response = await fetch(publicApiUrl('/model/providers/test'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config)
      })
      const data = (await response.json()) as { ok?: boolean; message?: string; error?: string }

      if (!response.ok || !data.ok) {
        throw new Error(data.error || '连接测试失败')
      }

      setTestMessage(data.message || '连接测试通过。')
    } catch (error) {
      setTestError(error instanceof Error ? error.message : '连接测试失败')
    } finally {
      setTesting(false)
    }
  }

  return (
    <main className="settingsShell">
      <aside className="settingsSidebar">
        <div className="workspacePicker">
          <div className="workspaceIcon">千</div>
          <span>千智企业工作台</span>
        </div>

        <nav className="sidebarNav">
          <Link href="/">
            <Home size={17} />
            工作流
          </Link>
          <Link href="/">
            <Bot size={17} />
            智能体
          </Link>
          <button type="button">
            <Search size={17} />
            全局搜索
          </button>
        </nav>

        <div className="sidebarGroup">
          <span>资源</span>
          <button type="button">
            <Table2 size={17} />
            数据表
          </button>
          <button type="button">
            <Files size={17} />
            文件库
          </button>
          <button type="button">
            <Database size={17} />
            知识库
          </button>
          <button type="button">
            <Wrench size={17} />
            集成插件
          </button>
          <button type="button">
            <Logs size={17} />
            运行日志
          </button>
        </div>

        <div className="sidebarFooter">
          <button type="button">
            <HelpCircle size={17} />
            帮助中心
          </button>
          <button className="active" type="button">
            <Settings size={17} />
            模型配置
          </button>
        </div>
      </aside>

      <section className="settingsWorkspace">
        <header className="settingsHeader">
          <div>
            <span>系统设置</span>
            <h1>模型配置</h1>
            <p>配置智能体和工作流调用的模型服务，保存后由服务端统一读取。</p>
          </div>
          <Link className="backLink" href="/">
            <ArrowLeft size={16} />
            返回工作台
          </Link>
        </header>

        <section className="settingsSummary">
          <article>
            <span>当前模型服务</span>
            <strong>{activePreset.name}</strong>
            <small>{activePreset.defaultModel}</small>
          </article>
          <article>
            <span>配置状态</span>
            <strong>{saved ? '已保存' : loading ? '读取中' : '待确认'}</strong>
            <small>保存后立即用于工作流与智能体运行</small>
          </article>
          <article>
            <span>连接测试</span>
            <strong>{testing ? '测试中' : testMessage ? '已通过' : '未测试'}</strong>
            <small>真实模型服务会发起一次轻量请求</small>
          </article>
        </section>

        <section className="settingsContent">
          <aside className="providerPanel">
            <div className="panelTitle">
              <Server size={18} />
              <span>模型服务商</span>
            </div>
            <div className="providerList">
              {modelProviderPresets.map((provider) => (
                <button
                  className={`providerButton ${provider.id === config.providerId ? 'active' : ''}`}
                  key={provider.id}
                  onClick={() => selectProvider(provider.id)}
                  type="button"
                >
                  <strong>{provider.name}</strong>
                  <span>{provider.description}</span>
                  <small>{provider.defaultModel}</small>
                </button>
              ))}
            </div>
          </aside>

          <form className="configPanel" onSubmit={saveConfig}>
            <div className="panelTitle">
              <SlidersHorizontal size={18} />
              <span>{loading ? '正在读取配置...' : '连接参数'}</span>
            </div>

            <label>
              <span>接口地址</span>
              <input
                onChange={(event) => updateConfig({ baseUrl: event.target.value })}
                placeholder="https://api.deepseek.com"
                required
                value={config.baseUrl}
              />
            </label>

            <label>
              <span>默认模型</span>
              <input
                onChange={(event) => updateConfig({ model: event.target.value })}
                placeholder="deepseek-chat"
                required
                value={config.model}
              />
            </label>

            <label>
              <span>访问密钥</span>
              <div className="secretInput">
                <KeyRound size={17} />
                <input
                  disabled={config.providerId === 'mock'}
                  onChange={(event) => updateConfig({ apiKey: event.target.value })}
                  placeholder={activePreset.keyHint}
                  type={showKey ? 'text' : 'password'}
                  value={config.apiKey}
                />
                <button onClick={() => setShowKey((current) => !current)} type="button">
                  {showKey ? <EyeOff size={17} /> : <Eye size={17} />}
                </button>
              </div>
            </label>

            <div className="numberGrid">
              <label>
                <span>随机性</span>
                <input
                  max="2"
                  min="0"
                  onChange={(event) => updateConfig({ temperature: Number(event.target.value) })}
                  step="0.1"
                  type="number"
                  value={config.temperature}
                />
              </label>
              <label>
                <span>最大输出长度</span>
                <input
                  max="128000"
                  min="256"
                  onChange={(event) => updateConfig({ maxTokens: Math.round(Number(event.target.value)) })}
                  step="1"
                  type="number"
                  value={config.maxTokens}
                />
              </label>
            </div>

            {testMessage ? (
              <div className="successBox">
                <CheckCircle2 size={17} />
                <span>{testMessage}</span>
              </div>
            ) : null}

            {testError ? (
              <div className="settingsError">
                <span>{testError}</span>
              </div>
            ) : null}

            <div className="configActions">
              <button className="testButton" disabled={testing} onClick={testConnection} type="button">
                <TestTube2 size={17} />
                {testing ? '测试中' : '测试连接'}
              </button>
              <button className="saveButton" type="submit">
                <Save size={17} />
                {saving ? '保存中' : saved ? '已保存' : '保存配置'}
              </button>
            </div>
          </form>

          <aside className="notePanel">
            <div className="panelTitle">
              <CheckCircle2 size={18} />
              <span>当前说明</span>
            </div>
            <ul>
              <li>本地模拟不会请求外部网络，适合无密钥开发。</li>
              <li>DeepSeek 和兼容接口会真实请求聊天补全接口。</li>
              <li>当前密钥明文保存在本地开发文件，生产版必须加密并按租户隔离。</li>
              <li>工作台运行会读取这份服务端配置，不再依赖浏览器本地缓存。</li>
            </ul>
          </aside>
        </section>
      </section>
    </main>
  )
}
