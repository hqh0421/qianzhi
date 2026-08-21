import type { FormEventHandler } from 'react'
import { Mail, Search, X } from 'lucide-react'
import type { GmailMessageDetail, GmailMessageSummary } from '@/features/integrations/api/integrations'

export function GmailMailboxDrawer(props: {
  query: string
  messages: GmailMessageSummary[]
  messageDetail: GmailMessageDetail | null
  loading: boolean
  loadingMessage: boolean
  error: string
  onClose: () => void
  onQueryChange: (value: string) => void
  onSearch: FormEventHandler<HTMLFormElement>
  onSelectMessage: (messageId: string) => void
}) {
  return <div className="marketplaceMailboxBackdrop" onMouseDown={props.onClose} role="presentation">
    <section aria-label="Gmail 邮件预览" aria-modal="true" className="marketplaceMailbox marketplaceMailboxDrawer" onMouseDown={(event) => event.stopPropagation()} role="dialog">
      <form className="marketplaceMailboxHeader" onSubmit={props.onSearch}>
        <div className="marketplaceMailboxTitle"><span><Mail size={18} /></span><div><p>Gmail 邮箱</p><h2>邮件浏览</h2></div></div>
        <label className="marketplaceMailboxSearch"><Search size={15} /><input aria-label="搜索 Gmail 邮件" onChange={(event) => props.onQueryChange(event.target.value)} placeholder="主题、发件人或关键词" value={props.query} /></label>
        <button className="ghostButton primaryAction" disabled={props.loading} type="submit">查询</button>
        <button aria-label="关闭邮件预览" className="marketplaceCardAction" onClick={props.onClose} title="关闭" type="button"><X size={18} /></button>
      </form>
      {props.error ? <div className="marketplaceInlineError marketplaceMailboxError" role="alert">{props.error}</div> : null}
      <div className="marketplaceMailboxWorkspace">
        <section className="marketplaceMailboxListPane" aria-label="邮件列表">
          <div className="marketplaceMailboxPaneTitle"><strong>最近邮件</strong><span>{props.messages.length ? `${props.messages.length} 封` : '最近 10 封'}</span></div>
          {props.loading ? <div className="marketplaceMailboxEmpty">正在读取邮件</div> : null}
          {!props.loading && !props.error && props.messages.length === 0 ? <div className="marketplaceMailboxEmpty">没有匹配的邮件</div> : null}
          {!props.loading && props.messages.length ? <div className="marketplaceMailboxMessages">
            {props.messages.map((message) => <button aria-pressed={props.messageDetail?.id === message.id} className={`marketplaceMailboxMessage ${props.messageDetail?.id === message.id ? 'active' : ''}`} key={message.id} onClick={() => props.onSelectMessage(message.id)} type="button"><div><strong>{message.subject || '无主题'}</strong><span>{message.from || '未知发件人'}</span></div><time>{message.date}</time><p>{message.snippet}</p></button>)}
          </div> : null}
        </section>
        <section className="marketplaceMailboxReadingPane" aria-label="邮件正文">
          {props.loadingMessage ? <div className="marketplaceMailboxEmpty">正在读取邮件正文</div> : null}
          {!props.loadingMessage && !props.messageDetail ? <div className="marketplaceMailboxReadingEmpty"><Mail size={24} /><strong>选择一封邮件</strong><span>邮件正文会在这里打开，无需离开插件管理页。</span></div> : null}
          {props.messageDetail ? <article className="marketplaceMailboxDetail"><div><strong>{props.messageDetail.subject || '无主题'}</strong><span>{props.messageDetail.from || '未知发件人'} · {props.messageDetail.date}</span></div><pre>{props.messageDetail.bodyText || '这封邮件没有可展示的纯文本正文。'}</pre>{props.messageDetail.bodyTruncated ? <p>正文过长，仅展示前 20,000 个字符。</p> : null}</article> : null}
        </section>
      </div>
    </section>
  </div>
}
