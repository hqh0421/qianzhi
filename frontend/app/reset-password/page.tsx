'use client'

import { FormEvent, Suspense, useState } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { apiPost } from '@/lib/api'
import '../login/page.css'

function ResetPasswordContent() {
  const params = useSearchParams(); const [done, setDone] = useState(false); const [error, setError] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const data = new FormData(event.currentTarget); const password = String(data.get('password') || ''); if (password !== data.get('confirm')) { setError('两次输入的密码不一致。'); return } try { await apiPost('/auth/password/reset', { token: params.get('token') || data.get('token'), new_password: password }); setDone(true) } catch { setError('重置链接无效或已过期。') } }
  return <main className="authPage"><section className="authHero"><div className="authBrand"><img src="/brand/qianzhi-qiyuan-mark.png" alt="千智启源" /><span>千智启源</span></div><div><p className="eyebrow">ACCOUNT SECURITY</p><h1>设置新的<br />登录密码</h1><p className="heroCopy">密码更新后，其他设备上的会话将失效。</p></div></section><section className="authPanel"><form className="authCard" onSubmit={submit}><div><p className="eyebrow">PASSWORD RESET</p><h2>重置密码</h2><p className="authHint">请设置至少 12 位的新密码。</p></div>{done ? <div className="authError" style={{ background: '#eefbf5', color: '#16845b' }}>密码已更新。<Link href="/login">前往登录</Link></div> : <><label>重置令牌<input name="token" defaultValue={params.get('token') || ''} required /></label><label>新密码<input name="password" type="password" minLength={12} required /></label><label>确认新密码<input name="confirm" type="password" minLength={12} required /></label>{error && <div className="authError">{error}</div>}<button className="authSubmit" type="submit">更新密码 <span>→</span></button></>}<p className="authSwitch"><Link href="/login">返回登录</Link></p></form></section></main>
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<main className="authPage"><section className="authHero" /><section className="authPanel"><div className="authCard"><p className="authHint">正在加载重置页面...</p></div></section></main>}>
      <ResetPasswordContent />
    </Suspense>
  )
}
