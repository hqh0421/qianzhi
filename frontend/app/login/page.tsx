'use client'

import { FormEvent, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { CircleAlert, Eye, EyeOff } from 'lucide-react'
import { apiPost } from '@/lib/api'
import { casdoorConfigured, startCasdoorRedirect } from '@/lib/casdoor'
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
  const formRef = useRef<HTMLFormElement>(null)
  const [registering, setRegistering] = useState(false)
  const [checkingSession, setCheckingSession] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [motionReady, setMotionReady] = useState(false)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  // 统一登录按钮显隐（P25 试点）：前端配置 + 后端 /auth/oidc/callback 可用性由后端配置决定
  const [oidcReady, setOidcReady] = useState(false)

  useEffect(() => {
    if (casdoorConfigured()) setOidcReady(true)
  }, [])

  useEffect(() => {
    let active = true
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 8_000)
    getCurrentUser(controller.signal)
      .then(() => {
        if (active) router.replace(requestedPath())
      })
      .catch(() => {
        if (active) setCheckingSession(false)
        void logout()
      })
      .finally(() => window.clearTimeout(timeout))
    return () => { active = false; controller.abort(); window.clearTimeout(timeout) }
  }, [router])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const email = String(form.get('email') || '').trim()
    const password = String(form.get('password') || '')
    const nextFieldErrors: Record<string, string> = {}

    if (registering && !String(form.get('name') || '').trim()) nextFieldErrors.name = '请输入你的姓名'
    if (registering && !String(form.get('workspace') || '').trim()) nextFieldErrors.workspace = '请输入工作区名称'
    if (!email) nextFieldErrors.email = '请输入邮箱地址'
    else if (!email.includes('@')) nextFieldErrors.email = '请在电子邮件地址中包含“@”，邮箱号缺少“@”'
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) nextFieldErrors.email = '请输入有效的电子邮件地址'
    if (!password) nextFieldErrors.password = '请输入密码'
    else if (registering && password.length < 12) nextFieldErrors.password = '密码至少需要 12 位字符'

    setFieldErrors(nextFieldErrors)
    setError('')
    if (Object.keys(nextFieldErrors).length) return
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
      window.location.replace(requestedPath())
    } catch (reason) {
      setError(typeof reason === 'object' && reason && 'message' in reason
        ? String(reason.message)
        : '登录失败，请稍后重试')
    } finally {
      setSubmitting(false)
    }
  }

  const disabled = checkingSession || submitting
  const PasswordIcon = showPassword ? EyeOff : Eye

  function switchAuthMode() {
    formRef.current?.reset()
    setError('')
    setFieldErrors({})
    setShowPassword(false)
    setRegistering(value => !value)
  }

  /** 统一账号登录：生成 PKCE 跳 Casdoor；回调落在 /login/callback */
  async function startOidc() {
    setError('')
    const ok = await startCasdoorRedirect()
    if (!ok) setError('统一登录未配置，请使用密码登录')
  }

  return (
    <main className="authPage">
      <section className="authShowcase" aria-label="千智启源智能工作台预览">
        <div className="showcaseFrame">
          <img className="showcasePoster" src="/login-media/home-updated.gif" alt="千智启源首页界面预览" />
          <video className={motionReady ? 'showcaseMotion isReady' : 'showcaseMotion'} autoPlay loop muted playsInline preload="metadata" aria-hidden="true" onCanPlay={() => setMotionReady(true)} onError={() => setMotionReady(false)}>
            <source src="/login-media/home-updated.mp4" type="video/mp4" />
          </video>
          <div className="showcaseOverlay" aria-hidden="true">
            <h1>让每个团队<br/>拥有 AI 执行力</h1>
            <p>对话、知识库、工作流与工具<br/>在一个安全可控的企业智能工作台中协同运行</p>
          </div>
        </div>
      </section>
      <section className="authPanel">
        <form ref={formRef} className="authCard" onSubmit={submit} aria-busy={disabled} noValidate>
          <div className="authHeader">
            <h2>{registering ? '创建工作区' : '欢迎使用千智'}</h2>
            <p>{checkingSession ? '正在确认登录状态…' : '千智启源 · AI 工作空间 · 从这里开始智能创作'}</p>
          </div>
          <div className="authFields">
            {registering && <>
              <div className="authField">
                <input className={fieldErrors.name ? 'isInvalid' : ''} aria-invalid={Boolean(fieldErrors.name)} aria-describedby={fieldErrors.name ? 'name-error' : undefined} name="name" required placeholder="请输入你的姓名" aria-label="姓名" autoComplete="name" disabled={disabled} onChange={() => setFieldErrors(current => ({ ...current, name: '' }))}/>
                {fieldErrors.name && <p className="authFieldError" id="name-error" role="alert"><CircleAlert aria-hidden="true" />{fieldErrors.name}</p>}
              </div>
              <div className="authField">
                <input className={fieldErrors.workspace ? 'isInvalid' : ''} aria-invalid={Boolean(fieldErrors.workspace)} aria-describedby={fieldErrors.workspace ? 'workspace-error' : undefined} name="workspace" required placeholder="请输入工作区名称（例：我的智能工作台）" aria-label="工作区名称" autoComplete="organization" disabled={disabled} onChange={() => setFieldErrors(current => ({ ...current, workspace: '' }))}/>
                {fieldErrors.workspace && <p className="authFieldError" id="workspace-error" role="alert"><CircleAlert aria-hidden="true" />{fieldErrors.workspace}</p>}
              </div>
            </>}
            <div className="authField">
              <input className={fieldErrors.email ? 'isInvalid' : ''} aria-invalid={Boolean(fieldErrors.email)} aria-describedby={fieldErrors.email ? 'email-error' : undefined} name="email" type="email" required placeholder="请输入邮箱号" aria-label="邮箱号" autoComplete="email" disabled={disabled} onChange={() => setFieldErrors(current => ({ ...current, email: '' }))}/>
              {fieldErrors.email && <p className="authFieldError" id="email-error" role="alert"><CircleAlert aria-hidden="true" />{fieldErrors.email}</p>}
            </div>
            <div className="authField">
              <div className="passwordField">
                <input className={fieldErrors.password ? 'isInvalid' : ''} aria-invalid={Boolean(fieldErrors.password)} aria-describedby={fieldErrors.password ? 'password-error' : undefined} name="password" type={showPassword ? 'text' : 'password'} required minLength={registering ? 12 : 1} placeholder={registering ? '请输入密码（至少12位字符）' : '请输入密码'} aria-label="密码" autoComplete={registering ? 'new-password' : 'current-password'} disabled={disabled} onChange={() => setFieldErrors(current => ({ ...current, password: '' }))}/>
                <button className="authPasswordToggle" type="button" aria-label={showPassword ? '隐藏密码' : '显示密码'} aria-pressed={showPassword} disabled={disabled} onClick={() => setShowPassword(value => !value)}>
                  <PasswordIcon aria-hidden="true" size={20} strokeWidth={1.5} />
                </button>
              </div>
              {fieldErrors.password && <p className="authFieldError" id="password-error" role="alert"><CircleAlert aria-hidden="true" />{fieldErrors.password}</p>}
            </div>
          </div>
          {error && <div className="authError" role="alert" aria-live="polite">{error}</div>}
          <button data-testid="auth-submit" className="authSubmit" type="submit" disabled={disabled}>{checkingSession ? '正在检查登录状态' : submitting ? (registering ? '正在创建工作区…' : '正在登录…') : registering ? '创建工作台' : '登录工作台'}</button>
          {!registering && oidcReady && (
            <button data-testid="auth-oidc" className="authSubmit" type="button" style={{ marginTop: 8, background: 'transparent', color: 'inherit', border: '1px solid rgba(0,0,0,0.15)' }} disabled={disabled} onClick={startOidc}>
              使用统一账号登录
            </button>
          )}
          {registering ? (
            <p className="authSwitch">已经有账号？ <button data-testid="auth-toggle-register" type="button" disabled={disabled} onClick={switchAuthMode}>去登录</button></p>
          ) : (
            <div className="authActions">
              <Link className="forgotLink" href="/forgot-password">忘记密码？</Link>
              <p className="authSwitch">没有账号？ <button data-testid="auth-toggle-register" type="button" disabled={disabled} onClick={switchAuthMode}>去创建</button></p>
            </div>
          )}
        </form>
      </section>
    </main>
  )
}
