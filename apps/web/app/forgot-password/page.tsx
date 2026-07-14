'use client'

import { FormEvent, useState } from 'react'
import Link from 'next/link'
import { apiPost } from '@/lib/api'
import '../login/page.css'

export default function ForgotPasswordPage() {
  const [sent, setSent] = useState(false); const [error, setError] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); setError(''); try { const data = new FormData(event.currentTarget); await apiPost('/auth/password/forgot', { email: data.get('email') }); setSent(true) } catch { setError('暂时无法提交请求，请稍后再试。') } }
  return <main className="authPage"><section className="authHero"><div className="authBrand"><img src="/brand/qianzhi-qiyuan-mark.png" alt="千智启源" /><span>千智启源</span></div><div><p className="eyebrow">ACCOUNT SECURITY</p><h1>找回你的<br />登录凭据</h1><p className="heroCopy">为保护账号安全，我们不会透露邮箱是否已注册。</p></div><div className="heroGrid"><span>安全令牌</span><span>30 分钟有效</span></div></section><section className="authPanel"><form className="authCard" onSubmit={submit}><div><p className="eyebrow">PASSWORD RESET</p><h2>忘记密码</h2><p className="authHint">输入账号邮箱，我们将发送重置说明。</p></div>{sent ? <div className="authError" style={{ background: '#eefbf5', color: '#16845b' }}>如果该邮箱存在，你将收到密码重置邮件。</div> : <><label>邮箱<input name="email" type="email" required placeholder="name@company.com" /></label>{error && <div className="authError">{error}</div>}<button className="authSubmit" type="submit">发送重置邮件 <span>→</span></button></>}<p className="authSwitch"><Link href="/login">返回登录</Link></p></form></section></main>
}
