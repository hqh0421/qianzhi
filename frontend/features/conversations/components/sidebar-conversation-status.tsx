import { RefreshCw } from 'lucide-react'

export function SidebarConversationStatus({ error, isEmpty, loading, onRetry }: { error: string | null; isEmpty: boolean; loading: boolean; onRetry: () => void }) {
  return (
    <>
      {loading && isEmpty ? <p>加载中...</p> : null}
      {error ? (
        <div className="sidebarConversationError" role="alert">
          <span>{error}</span>
          <button
            disabled={loading}
            onClick={onRetry}
            title="重新加载对话记录"
            type="button"
          >
            <RefreshCw size={13} />
          </button>
        </div>
      ) : null}
      {!loading && !error && isEmpty ? <p>暂无对话记录</p> : null}
    </>
  )
}
