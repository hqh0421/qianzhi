import { PackageOpen, Search } from 'lucide-react'

export function PluginMineNotices({ installationsError, providerConfigsError, oauthFeedback }: {
  installationsError: string
  providerConfigsError: string
  oauthFeedback: string
}) {
  return <>
    {installationsError ? <div className="marketplaceInlineError" role="alert">{installationsError}</div> : null}
    {providerConfigsError ? <div className="marketplaceInlineError" role="alert">{providerConfigsError}</div> : null}
    {oauthFeedback ? <div className="marketplaceOauthFeedback" role="status">{oauthFeedback}</div> : null}
  </>
}

export function PluginMineEmpty({ onBrowse }: { onBrowse: () => void }) {
  return <div className="marketplaceEmpty marketplaceMineEmpty">
    <PackageOpen size={26} />
    <h1>暂无已安装插件</h1>
    <p>这里管理已安装插件、账号连接、租户验收和 Agent 动作权限。</p>
    <button className="marketplaceTextButton" onClick={onBrowse} type="button">浏览市场</button>
  </div>
}

export function PluginMineNoMatches() {
  return <div className="marketplaceEmpty marketplaceMineEmpty"><Search size={22} /><h2>没有匹配的插件</h2><p>调整搜索词或筛选条件试试。</p></div>
}
