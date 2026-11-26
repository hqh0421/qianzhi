'use client'

import { FormEvent, useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { CircleAlert } from 'lucide-react'
import { apiPost } from '@/lib/api'
import { consumeOidcState } from '@/lib/casdoor'
import { AuthReply, persistAuthenticatedWorkspace, safeNextPath } from '@/lib/auth-session'
import '../page.css'
import '../links.css'

function requestedPath() {
  return safeNextPath(new URLSearchParams(window.location.search).get('next'))
}

type CallbackPhase = 'loading' | 'binding' | 'failed'

/**
 * 统一登录回调页（P25 试点）：Casdoor 授权码落点。
 * - 后端换会话成功 → 与密码登录同构进入系统；
 * - needs_binding → 展示绑定表单（本地账号密码确认，防账号接管）；
 * - 失败 → 提示回退密码登录。
 */
export default function LoginCallbackPage() {
  const router = useRouter()
  const [phase, setPhase] = useState<CallbackPhase>('loading')
  const [message, setMessage] = useState('')
  const [ticket, setTicket] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const oauthError = params.get('error')
    const stored = consumeOidcState(params.get('state'))
    const code = params.get('code')
    if (oauthError) {
      setPhase('failed')
      setMessage('统一登录已取消，可返回登录页使用密码登录')
      return
    }
    if (!code || !stored) {
      setPhase('failed')
      setMessage('登录状态无效或已超时，请返回登录页重新发起')
      return
    }
    void (async () => {
      try {
        const reply = await apiPost<AuthReply & { needs_binding?: boolean; ticket?: string; display_name?: string }>(
          '/auth/oidc/callback',
          { code, code_verifier: stored.verifier, redirect_uri: stored.redirectUri },
          { auth: 'none' },
        )
        if (reply.needs_binding) {
          setTicket(reply.ticket ?? '')
          setDisplayName(reply.display_name ?? '')
          setPhase('binding')
          return
        }
        if (reply.access_token) {
          persistAuthenticatedWorkspace(reply)
          window.location.replace(requestedPath())
          return
        }
        setPhase('failed')
        setMessage('统一登录返回异常，请重试')
      } catch (reason) {
        setPhase('failed')
        setMessage(typeof reason === 'object' && reason && 'message' in reason ? String(reason.message) : '统一登录失败，请稍后重试')
      }
    })()
  }, [router])

  async function submitBind(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return
    const form = new FormData(event.currentTarget)
    const email = String(form.get('email') || '').trim()
    const password = String(form.get('password') || '')
    if (!email || !password) {
      setMessage('请输入本地账号的邮箱和密码完成绑定')
      return
    }
    setSubmitting(true)
    setMessage('')
    try {
      const reply = await apiPost<AuthReply>('/auth/oidc/bind', { ticket, email, password }, { auth: 'none' })
      persistAuthenticatedWorkspace(reply)
      window.location.replace(requestedPath())
    } catch (reason) {
      setMessage(typeof reason === 'object' && reason && 'message' in reason ? String(reason.message) : '绑定失败，请稍后重试')
      setSubmitting(false)
    }
  }

  return (
    <main className="authPage">
      <section className="authPanel" style={{ margin: '0 auto' }}>
        {phase === 'binding' ? (
          <form className="authCard" onSubmit={submitBind} aria-busy={submitting} noValidate>
            <div className="authHeader">
              <h2>绑定本地账号</h2>
              <p>统一账号（{displayName || 'Casdoor 用户'}）尚未绑定千智本地账号，请输入现有账号密码完成一次性绑定。</p>
            </div>
            <div className="authFields">
              <div className="authField">
                <input name="email" type="email" required placeholder="本地账号邮箱" aria-label="邮箱号" autoComplete="email" disabled={submitting} />
              </div>
              <div className="authField">
                <input name="password" type="password" required placeholder="本地账号密码" aria-label="密码" autoComplete="current-password" disabled={submitting} />
              </div>
            </div>
            {message && <div className="authError" role="alert" aria-live="polite">{message}</div>}
            <button data-testid="oidc-bind-submit" className="authSubmit" type="submit" disabled={submitting}>
              {submitting ? '正在绑定…' : '绑定并进入'}
            </button>
            <p className="authSwitch">不想绑定？ <button type="button" onClick={() => router.replace('/login')}>返回密码登录</button></p>
          </form>
        ) : (
          <div className="authCard">
            <div className="authHeader">
              <h2>{phase === 'failed' ? '统一登录未完成' : '正在完成统一登录…'}</h2>
              {phase === 'failed' && (
                <p className="authFieldError" role="alert"><CircleAlert aria-hidden="true" />{message || '请重试'}</p>
              )}
            </div>
            <button className="authSubmit" type="button" onClick={() => router.replace('/login')}>返回密码登录</button>
          </div>
        )}
      </section>
    </main>
  )
}
