import Link from 'next/link'

export function SidebarFlowAppsLink() {
  return (
    <div className="sidebarGroup sidebarFlowAppsGroup">
      <Link href="/workflow-apps" title="流程应用"><img className="homeSidebarIcon" src="/home-ui/new-chat.png" alt="" /><span>流程应用</span></Link>
    </div>
  )
}
