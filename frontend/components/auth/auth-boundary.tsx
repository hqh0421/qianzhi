'use client'

import { createContext, useContext, useEffect, useState } from 'react'
import { usePathname, useRouter } from 'next/navigation'
import {
  getAuthenticatedWorkspaces,
  getCurrentUser,
  logout,
  persistAuthenticatedWorkspace,
  type AuthUser,
} from '@/lib/auth-session'

const PUBLIC_PAGES = new Set(['/login', '/forgot-password', '/reset-password', '/billing/alipay/return'])
const AuthContext = createContext<{ user: AuthUser | null; updateUser: (user: AuthUser) => void }>({ user: null, updateUser: () => undefined })

export function useAuth() {
  return useContext(AuthContext)
}

export function AuthBoundary({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const router = useRouter()
  const isPublicPage = PUBLIC_PAGES.has(pathname)
  const [authenticated, setAuthenticated] = useState(isPublicPage)
  const [user, setUser] = useState<AuthUser | null>(null)

  useEffect(() => {
    let active = true
    if (isPublicPage) {
      setUser(null)
      setAuthenticated(true)
      return () => { active = false }
    }

    setUser(null)
    setAuthenticated(false)
    let timedOut = false
    const redirectToLogin = () => {
      // Logging out is best-effort cleanup. Navigation must not wait for an
      // unavailable API, otherwise the full-page auth guard can hang forever.
      void logout()
      if (!active) return
      const next = `${window.location.pathname}${window.location.search}`
      router.replace(`/login?next=${encodeURIComponent(next)}`)
    }
    const timeout = window.setTimeout(() => {
      if (!active) return
      timedOut = true
      redirectToLogin()
    }, 8_000)

    // This signal-less GET participates in the shared in-flight request. During
    // Strict Mode's setup-cleanup-setup probe, both effects reuse one request.
    Promise.all([getCurrentUser(), getAuthenticatedWorkspaces()])
      .then(([nextUser, workspaces]) => {
        if (!active || timedOut) return
        persistAuthenticatedWorkspace({ workspaces })
        setUser(nextUser)
        setAuthenticated(true)
      })
      .catch(() => {
        if (!active || timedOut) return
        redirectToLogin()
      })
      .finally(() => window.clearTimeout(timeout))

    return () => { active = false; window.clearTimeout(timeout) }
  }, [isPublicPage, router])

  if (!authenticated) {
    return <main aria-live="polite" style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', color: '#64748b' }}>正在确认登录状态…</main>
  }

  return <AuthContext.Provider value={{ user, updateUser: setUser }}>{children}</AuthContext.Provider>
}
