import Link from 'next/link'

type SidebarAccount = {
  name: string
  email: string
  avatar?: string | null
}

export function SidebarAccountFooter({ currentUser, onLogout }: { currentUser: SidebarAccount | null; onLogout: () => Promise<void> }) {
  return (
    <div className="sidebarFooter">
      {currentUser && (
        <Link className="sidebarAccount" href="/account/profile" title={`${currentUser.name} · 个人资料与安全`}>
          <div className={`sidebarAccountAvatar${currentUser.avatar ? ' hasAvatar' : ''}`}>{currentUser.avatar ? <img src={currentUser.avatar} alt={`${currentUser.name} 的头像`} /> : (currentUser.name.trim().slice(0, 2) || '?')}</div>
          <span className="sidebarAccountMeta"><strong>{currentUser.name}</strong><small>{currentUser.email}</small></span>
        </Link>
      )}
      <div className="sidebarFooterActions"><button className="sidebarLogoutButton" title="退出登录" type="button" onClick={onLogout}><img src="/home-ui/logout.png" alt="" /></button><button className="sidebarHelpLink" title="帮助与反馈" type="button"><span className="sidebarHelpIcon" aria-hidden="true">?</span><span>帮助与反馈</span></button></div>
    </div>
  )
}
