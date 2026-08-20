import type { IntegrationReleaseOperation } from '@/features/integrations/api/integrations'
import { releaseOperationErrorLabels, releaseOperationStatus } from '@/features/integrations/model/integrations'

export function PluginReleaseOperations({ loading, records, onRefresh }: {
  loading: boolean
  records: IntegrationReleaseOperation[] | undefined
  onRefresh: () => void
}) {
  return <section aria-label="发布操作记录" aria-live="polite" className="marketplaceReleaseOperations">
    <div className="marketplaceReleaseOperationsHeader">
      <div><strong>发布操作记录</strong><span>仅展示版本、状态和脱敏恢复原因</span></div>
      <button className="ghostButton" disabled={loading} onClick={onRefresh} type="button">{loading ? '刷新中…' : '刷新'}</button>
    </div>
    {loading && !records ? <p className="marketplaceReleaseOperationsEmpty">正在读取发布记录…</p> : records?.length ? (
      <ul className="marketplaceReleaseOperationsList">
        {records.map((operation) => {
          const presentation = releaseOperationStatus(operation)
          return <li key={operation.id}>
            <div className="marketplaceReleaseOperationSummary">
              <div><strong>{operation.operationType === 'upgrade' ? '升级' : '回滚'} v{operation.fromVersion} → v{operation.targetVersion}</strong><span>{new Date(operation.createdAt).toLocaleString('zh-CN')}</span></div>
              <span className={`marketplaceReleaseOperationStatus ${presentation.tone}`}>{presentation.label}</span>
            </div>
            {operation.errorCode ? <p>{releaseOperationErrorLabels[operation.errorCode] || '操作失败，请重新审阅后重试'}</p> : presentation.label === '执行中断待复核' ? <p>服务中断或执行超时，请先核对当前安装版本，再重新获取预览。</p> : null}
          </li>
        })}
      </ul>
    ) : <p className="marketplaceReleaseOperationsEmpty">暂无升级或回滚操作记录。</p>}
  </section>
}
