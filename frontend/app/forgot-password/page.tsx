'use client'

import { FormEvent, useState } from 'react'
import Link from 'next/link'
import { apiPost } from '@/lib/api'
import '../login/page.css'

export default function ForgotPasswordPage() {
  const [sent, setSent] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [motionReady, setMotionReady] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setError('')
    setSubmitting(true)
    try {
      await apiPost('/auth/password/forgot', { email: data.get('email') }, { auth: 'none' })
      setSent(true)
    } catch {
      setError('暂时无法发送重置邮件，请稍后再试。')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="authPage forgotPasswordPage">
      <section className="authShowcase" aria-label="千智启源智能工作台预览">
        <div className="showcaseFrame">
          <img className="showcasePoster" src="/login-media/home-updated.gif" alt="千智启源首页界面预览" />
          <video
            className={motionReady ? 'showcaseMotion isReady' : 'showcaseMotion'}
            autoPlay
            loop
            muted
            playsInline
            preload="metadata"
            aria-hidden="true"
            onCanPlay={() => setMotionReady(true)}
            onError={() => setMotionReady(false)}
          >
            <source src="/login-media/home-updated.mp4" type="video/mp4" />
          </video>
          <div className="showcaseOverlay" aria-hidden="true">
            <h1>让每个团队<br />拥有 AI 执行力</h1>
            <p>对话、知识库、工作流与工具<br />在一个安全可控的企业智能工作台中协同运行</p>
          </div>
        </div>
      </section>

      <section className="authPanel">
        <form className="authCard forgotPasswordCard" onSubmit={submit} aria-busy={submitting}>
          <div className="authHeader">
            <h2>{sent ? '邮件已发送' : '忘记密码'}</h2>
            <p>{sent ? '请前往邮箱查看密码重置说明' : '输入账号邮箱 · 获取密码重置说明'}</p>
          </div>

          {sent ? (
            <div className="forgotPasswordSuccess" role="status" aria-live="polite">
              <span className="forgotPasswordSuccessIcon" aria-hidden="true">✓</span>
              <p>如果该邮箱已注册，你将收到密码重置邮件。</p>
            </div>
          ) : (
            <>
              <div className="authFields">
                <input
                  name="email"
                  type="email"
                  required
                  placeholder="请输入邮箱号"
                  aria-label="邮箱号"
                  autoComplete="email"
                  disabled={submitting}
                />
              </div>
              {error && <div className="authError" role="alert" aria-live="polite">{error}</div>}
              <button className="authSubmit" type="submit" disabled={submitting}>
                {submitting ? '正在发送…' : '发送重置邮件'}
              </button>
            </>
          )}

          <p className="authSwitch forgotPasswordBack">
            <Link href="/login">返回登录</Link>
          </p>
        </form>
      </section>
    </main>
  )
}
