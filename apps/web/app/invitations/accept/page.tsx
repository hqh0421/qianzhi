'use client'

import { FormEvent, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { apiPost } from '@/lib/api'
import '../../login/page.css'

export default function AcceptInvitationPage() {
  const router = useRouter(); const params = useSearchParams(); const [error, setError] = useState(''); const [token, setToken] = useState('')
  useEffect(() => setToken(params.get('token') || ''), [params])
  async function accept(event: FormEvent<HTMLFormElement>) { event.preventDefault(); setError(''); try { const workspace = await apiPost<{ id: string }>('/auth/invitations/accept', { token }); localStorage.setItem('qianzhi_workspace_id', workspace.id); router.replace('/settings/workspace') } catch (reason) { setError(typeof reason === 'object' && reason && 'message' in reason ? String(reason.message) : '邀请无效或已过期。') } }
  return <main className="authPage"><section className="authHero"><div className="authBrand"><img src="/brand/qianzhi-qiyuan-mark.png" alt="千智启源" /><span>千智启源</span></div><div><p className="eyebrow">WORKSPACE INVITATION</p><h1>加入团队<br />开始协作</h1><p className="heroCopy">请使用收到邀请的邮箱登录；邀请令牌仅可使用一次。</p></div></section><section className="authPanel"><form className="authCard" onSubmit={accept}><div><p className="eyebrow">INVITATION</p><h2>接受工作区邀请</h2><p className="authHint">确认后将获得目标工作区对应的角色权限。</p></div><label>邀请令牌<input data-testid="invitation-token" value={token} onChange={e => setToken(e.target.value)} required placeholder="粘贴邀请令牌" /></label>{error && <div className="authError">{error}</div>}<button data-testid="accept-invitation" className="authSubmit" type="submit">接受邀请 <span>→</span></button></form></section></main>
}
