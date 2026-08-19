import Link from 'next/link'
import type { WorkspaceModule } from '@/features/workspace/model/workspace-page'

export function SidebarPrimaryNav({ activeModule, onNewChat }: { activeModule: WorkspaceModule; onNewChat: () => void }) {
  return (
    <nav className="sidebarNav">
      <button className={activeModule === 'chat' ? 'active' : ''} onClick={onNewChat} title="新对话" type="button"><img className="homeSidebarIcon" src="/home-ui/new-chat.png" alt="" /><span>新对话</span></button>
      <Link className="sidebarAgentLink" href="/agents" title="智能体"><img className="homeSidebarIcon" src="/home-ui/agent.png" alt="" /><span>智能体</span></Link>
    </nav>
  )
}
