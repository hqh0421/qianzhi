import Link from 'next/link'
import type { WorkspaceModule } from '@/features/workspace/model/workspace-page'

export function SidebarResourceLinks({ activeModule, onOpenLogs }: { activeModule: WorkspaceModule; onOpenLogs: () => void }) {
  return (
    <div className="sidebarGroup sidebarResourcesGroup">
      <span>资源</span>
      <Link href="/tables" title="数据表"><img className="homeSidebarIcon" src="/home-ui/table.png" alt="" /><span>数据表</span></Link>
      <Link href="/files" title="文件库"><img className="homeSidebarIcon" src="/home-ui/files.png" alt="" /><span>文件库</span></Link>
      <Link href="/knowledge" title="知识库"><img className="homeSidebarIcon" src="/home-ui/knowledge.png" alt="" /><span>知识库</span></Link>
      <Link href="/integrations" title="集成插件"><img className="homeSidebarIcon" src="/home-ui/integrations.png" alt="" /><span>集成插件</span></Link>
      <button className={activeModule === 'logs' ? 'active' : ''} onClick={onOpenLogs} title="运行日志" type="button"><img className="homeSidebarIcon" src="/home-ui/logs.png" alt="" /><span>运行日志</span></button>
      <Link href="/settings/models" title="模型配置"><img className="homeSidebarIcon" src="/home-ui/models.png" alt="" /><span>模型配置</span></Link>
    </div>
  )
}
