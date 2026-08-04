'use client'

import { FormEvent, useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { apiPost } from '@/lib/api'
import {
  AuthReply,
  getCurrentUser,
  logout,
  persistAuthenticatedWorkspace,
  safeNextPath,
} from '@/lib/auth-session'
import './page.css'
import './links.css'

function requestedPath() {
  return safeNextPath(new URLSearchParams(window.location.search).get('next'))
}

export default function LoginPage() {
  const router = useRouter()
  const [registering, setRegistering] = useState(false)
  const [checkingSession, setCheckingSession] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 8_000)
    getCurrentUser(controller.signal)
      .then(() => {
        if (active) router.replace(requestedPath())
      })
      .catch(() => {
        // The login form should become usable as soon as session probing
        // fails. Server-side logout is cleanup and must not block the UI.
        if (active) setCheckingSession(false)
        void logout()
      })
      .finally(() => window.clearTimeout(timeout))
    return () => { active = false; controller.abort(); window.clearTimeout(timeout) }
  }, [router])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setError('')
    setSubmitting(true)
    try {
      const reply = await apiPost<AuthReply>(
        registering ? '/auth/register' : '/auth/login',
        registering
          ? {
              email: form.get('email'),
              password: form.get('password'),
              name: form.get('name'),
              workspace_name: form.get('workspace'),
            }
          : { email: form.get('email'), password: form.get('password') },
        { auth: 'none' },
      )
      persistAuthenticatedWorkspace(reply)
      // Use a document navigation so the middleware sees the freshly issued
      // HttpOnly cookies before rendering the protected workspace route.
      window.location.replace(requestedPath())
    } catch (reason) {
      setError(typeof reason === 'object' && reason && 'message' in reason
        ? String(reason.message)
        : '登录失败，请稍后重试')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="authPage">
      <section className="authHero">
        <div className="authBrand"><img src="/brand/qianzhi-qiyuan-mark.png" alt="千智启源"/><span>千智启源</span></div>
        <div><p className="eyebrow">QIANZHI QIYUAN · AI WORKSPACE</p><h1>让每个团队<br/>拥有 AI 执行力</h1><p className="heroCopy">对话、知识库、工作流与工具，在一个安全可控的企业智能工作台中协同运行。</p></div>
        <div className="heroGrid"><span>对话即操作</span><span>工作流可追溯</span><span>企业级安全边界</span></div>
      </section>
      <section className="authPanel">
        <form className="authCard" onSubmit={submit}>
          <div><p className="eyebrow">WELCOME</p><h2>{registering ? '创建工作区' : '欢迎回来'}</h2><p className="authHint">{checkingSession ? '正在确认登录状态…' : registering ? '创建你的千智启源智能工作台。' : '登录后继续你的智能工作。'}</p></div>
          {registering && <><label>姓名<input name="name" required placeholder="你的姓名"/></label><label>工作区名称<input name="workspace" required placeholder="例如：我的智能工作台"/></label></>}
          <label>邮箱<input name="email" type="email" required placeholder="name@example.com" disabled={checkingSession || submitting}/></label>
          <label>密码<input name="password" type="password" required minLength={registering ? 12 : 1} placeholder={registering ? '至少 12 位字符' : '输入密码'} disabled={checkingSession || submitting}/></label>
          {!registering && <Link className="forgotLink" href="/forgot-password">忘记密码？</Link>}
          {error && <div className="authError">{error}</div>}
          <button data-testid="auth-submit" className="authSubmit" type="submit" disabled={checkingSession || submitting}>{checkingSession ? '正在检查登录状态' : submitting ? '正在登录…' : registering ? '创建并进入工作区' : '登录工作台'} <span>→</span></button>
          <p className="authSwitch">{registering ? '已经有账号？' : '首次使用千智启源？'} <button data-testid="auth-toggle-register" type="button" disabled={checkingSession || submitting} onClick={() => setRegistering(value => !value)}>{registering ? '去登录' : '创建工作区'}</button></p>
        </form>
      </section>
    </main>
  )
}
