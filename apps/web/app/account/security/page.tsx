'use client'

import { FormEvent, useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { apiDelete, apiGet, apiPatch } from '@/lib/api'
import '../../login/page.css'

type SessionItem = {
  id: string
  expiresAt: string
  revokedAt?: string | null
  createdAt: string
  ipAddress?: string
  userAgent?: string
}

function formatDateTime(value?: string | null) {
  if (!value) return '-'
  try {
    return new Intl.DateTimeFormat('zh-CN', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    }).format(new Date(value))
  } catch {
    return value
  }
}

export default function SecurityPage() {
  const router = useRouter()
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  const [sessions, setSessions] = useState<SessionItem[]>([])
  const [loadingSessions, setLoadingSessions] = useState(true)

  async function loadSessions() {
    setLoadingSessions(true)
    try {
      const reply = await apiGet<{ sessions: SessionItem[] }>('/auth/sessions')
      setSessions(reply.sessions || [])
    } finally {
      setLoadingSessions(false)
    }
  }

  useEffect(() => {
    loadSessions().catch(() => setLoadingSessions(false))
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    const form = new FormData(event.currentTarget)
    const next = String(form.get('new_password') || '')
    if (next !== form.get('confirm_password')) {
      setError('两次输入的新密码不一致。')
      return
    }
    try {
      await apiPatch('/auth/me/password', {
        current_password: form.get('current_password'),
        new_password: next,
      })
      setDone(true)
      await loadSessions()
    } catch (reason) {
      setError(typeof reason === 'object' && reason && 'message' in reason
        ? String(reason.message)
        : '修改失败，请检查当前密码。')
    }
  }

  async function revokeSession(sessionId: string) {
    await apiDelete(`/auth/sessions/${sessionId}`)
    await loadSessions()
  }

  return (
    <main className="authPage">
      <section className="authHero">
        <div className="authBrand">
          <img src="/brand/qianzhi-qiyuan-mark.png" alt="千智启源" />
          <span>千智启源</span>
        </div>
        <div>
          <p className="eyebrow">ACCOUNT SECURITY</p>
          <h1>管理你的<br />账号安全</h1>
          <p className="heroCopy">更新密码、查看登录会话，并撤销不再使用的设备。</p>
        </div>
      </section>

      <section className="authPanel">
        <div className="authCard" style={{ gap: 18 }}>
          <form onSubmit={submit} style={{ display: 'grid', gap: 14 }}>
            <div>
              <p className="eyebrow">SECURITY</p>
              <h2>修改密码</h2>
              <p className="authHint">使用至少 12 位的新密码保护账号。</p>
            </div>
            {done ? (
              <div className="authError" style={{ background: '#eefbf5', color: '#16845b' }}>
                密码已更新，其他设备上的会话已失效。
                <button type="button" onClick={() => router.push('/')}>返回工作台</button>
              </div>
            ) : (
              <>
                <label>当前密码<input name="current_password" type="password" required /></label>
                <label>新密码<input name="new_password" type="password" minLength={12} required /></label>
                <label>确认新密码<input name="confirm_password" type="password" minLength={12} required /></label>
                {error && <div className="authError">{error}</div>}
                <button className="authSubmit" type="submit">更新密码 <span>→</span></button>
              </>
            )}
          </form>

          <div style={{ borderTop: '1px solid #e5e7eb', paddingTop: 18 }}>
            <p className="eyebrow">SESSIONS</p>
            <h2>登录会话</h2>
            <p className="authHint">撤销异常或旧设备上的登录状态。</p>
            <div style={{ display: 'grid', gap: 8, marginTop: 12 }}>
              {loadingSessions ? (
                <p className="authHint">正在加载会话...</p>
              ) : sessions.length === 0 ? (
                <p className="authHint">暂无会话记录。</p>
              ) : sessions.map((session) => (
                <div
                  key={session.id}
                  style={{
                    alignItems: 'center',
                    border: '1px solid #e5e7eb',
                    borderRadius: 8,
                    display: 'grid',
                    gap: 8,
                    gridTemplateColumns: '1fr auto',
                    padding: '10px 12px',
                  }}
                >
                  <div>
                    <b style={{ color: '#111827', fontSize: 13 }}>{session.revokedAt ? '已撤销会话' : '有效会话'}</b>
                    <p className="authHint" style={{ margin: '4px 0 0' }}>
                      创建 {formatDateTime(session.createdAt)} · 过期 {formatDateTime(session.expiresAt)}
                    </p>
                    {(session.ipAddress || session.userAgent) && (
                      <p className="authHint" style={{ margin: '4px 0 0', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={session.userAgent || session.ipAddress}>
                        {session.ipAddress || '未知 IP'} · {session.userAgent || '未知设备'}
                      </p>
                    )}
                  </div>
                  <button
                    disabled={Boolean(session.revokedAt)}
                    onClick={() => revokeSession(session.id)}
                    style={{
                      background: 'transparent',
                      border: 0,
                      color: session.revokedAt ? '#98a2b3' : '#d92d20',
                      cursor: session.revokedAt ? 'default' : 'pointer',
                      fontSize: 12,
                    }}
                    type="button"
                  >
                    {session.revokedAt ? '已撤销' : '撤销'}
                  </button>
                </div>
              ))}
            </div>
          </div>

          <p className="authSwitch"><Link href="/">返回工作台</Link></p>
        </div>
      </section>
    </main>
  )
}
