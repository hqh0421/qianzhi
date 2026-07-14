'use client'

import { useEffect, useState } from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { getCurrentUser, logout } from '@/lib/auth-session'

const PUBLIC_PAGES = new Set(['/login', '/forgot-password', '/reset-password'])

export function AuthBoundary({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const router = useRouter()
  const isPublicPage = PUBLIC_PAGES.has(pathname)
  const [authenticated, setAuthenticated] = useState(isPublicPage)

  useEffect(() => {
    let active = true
    if (isPublicPage) {
      setAuthenticated(true)
      return () => { active = false }
    }

    setAuthenticated(false)
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 8_000)
    getCurrentUser(controller.signal)
      .then(() => {
        if (active) setAuthenticated(true)
      })
      .catch(async () => {
        await logout()
        if (!active) return
        const next = `${window.location.pathname}${window.location.search}`
        router.replace(`/login?next=${encodeURIComponent(next)}`)
      })
      .finally(() => window.clearTimeout(timeout))

    return () => { active = false; controller.abort(); window.clearTimeout(timeout) }
  }, [isPublicPage, pathname, router])

  if (!authenticated) {
    return <main aria-live="polite" style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', color: '#64748b' }}>正在确认登录状态…</main>
  }

  return children
}
