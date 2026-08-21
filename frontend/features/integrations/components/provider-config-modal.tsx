import type { FormEventHandler } from 'react'
import { Clock3, X } from 'lucide-react'
import type { IntegrationAuthorizationMode, IntegrationProvider, IntegrationProviderConfigOverview } from '@/features/integrations/api/integrations'
import { authorizationModeLabels, providerNames } from '@/features/integrations/model/integrations'

export function ProviderConfigModal(props: {
  provider: IntegrationProvider
  config: IntegrationProviderConfigOverview | null
  credentials: Record<string, string>
  authorizationMode: IntegrationAuthorizationMode
  error: string
  saving: boolean
  onClose: () => void
  onCredentialChange: (key: string, value: string) => void
  onSubmit: FormEventHandler<HTMLFormElement>
}) {
  const config = props.config
  return <div className="marketplaceModalBackdrop" onMouseDown={props.onClose} role="presentation">
    <form className="marketplaceProviderModal" onMouseDown={(event) => event.stopPropagation()} onSubmit={props.onSubmit}>
      <header className="marketplaceProviderFormHeader">
        <div><p>本地应用配置</p><h2>{config?.name || providerNames[props.provider]}</h2></div>
        <button aria-label="关闭应用配置" className="marketplaceCardAction" onClick={props.onClose} title="关闭" type="button"><X size={19} /></button>
      </header>
      {config ? <>
        <section className="marketplaceProviderGuide">
          <strong>配置前准备</strong><p>{config.summary}</p><div className="marketplaceProviderGuideFields">需要填写：{config.credentialFields.map((field) => field.label).join('、')}</div><ol>{config.setupSteps.map((step) => <li key={step}>{step}</li>)}</ol>
          {props.provider === 'gmail' || props.provider === 'google-calendar' ? <p className="marketplaceCallbackHint">Google OAuth 回调地址：<code>{typeof window !== 'undefined' ? `${window.location.origin}/api/v1/integrations/oauth/${props.provider}/callback` : `/api/v1/integrations/oauth/${props.provider}/callback`}</code></p> : null}
          {props.provider === 'outlook' ? <p className="marketplaceCallbackHint">Microsoft OAuth 回调地址：<code>{typeof window !== 'undefined' ? `${window.location.origin}/api/v1/integrations/oauth/outlook/callback` : '/api/v1/integrations/oauth/outlook/callback'}</code></p> : null}
          {props.provider === 'github' ? <p className="marketplaceCallbackHint">GitHub OAuth 回调地址：<code>{typeof window !== 'undefined' ? `${window.location.origin}/api/v1/integrations/oauth/github/callback` : '/api/v1/integrations/oauth/github/callback'}</code></p> : null}
        </section>
        {config.credentialFields.map((field) => <label key={field.key}><span>{field.label}</span><input autoComplete={field.secret ? 'new-password' : 'off'} onChange={(event) => props.onCredentialChange(field.key, event.target.value)} placeholder={config.configured ? '留空则保留已保存值' : field.placeholder} required={field.required && !config.configured} type={field.secret ? 'password' : 'text'} value={props.credentials[field.key] || ''} /></label>)}
        <label><span>授权模式</span><select disabled value={props.authorizationMode}><option value={config.authorizationMode}>{authorizationModeLabels[config.authorizationMode]}</option></select></label>
        {!config.runtimeReady ? <div className="marketplaceDetailNotice"><Clock3 size={16} /> 本次仅加密保存应用配置；运行连接和动作将在对应 MCP / Connector 接入后开放。</div> : null}
      </> : <div className="marketplaceProviderGuide">正在读取配置字段…</div>}
      {props.error ? <div className="marketplaceInlineError" role="alert">{props.error}</div> : null}
      <div className="marketplaceProviderFormActions"><button className="ghostButton" onClick={props.onClose} type="button">取消</button><button className="marketplaceInstallButton" disabled={props.saving || !config} type="submit">{props.saving ? '保存中…' : '保存配置'}</button></div>
    </form>
  </div>
}
