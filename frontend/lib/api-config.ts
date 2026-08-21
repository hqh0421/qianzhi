/**
 * API 配置层 — 对齐 Dify config/index.ts 模式
 *
 * 前端通过 Next.js rewrite（/api/v1/:path* → 后端）调用 API，
 * 无需关心后端 origin，直接用相对路径即可。
 *
 * API route（app/api/）需要直连后端时使用 backendApiUrl()。
 */

const DEFAULT_BACKEND_ORIGIN = 'http://localhost:18080'

function trimTrailingSlash(value: string) {
  return value.replace(/\/+$/, '')
}

function ensureLeadingSlash(path: string) {
  return path.startsWith('/') ? path : `/${path}`
}

// ── 路径前缀 ──
export const API_PREFIX = '/api/v1'

// ── 后端 origin（仅 API route / SSR 使用）──
export function backendOrigin() {
  return trimTrailingSlash(
    process.env.BACKEND_API_URL?.trim() ||
      process.env.NEXT_PUBLIC_API_BASE?.trim() ||
      DEFAULT_BACKEND_ORIGIN,
  )
}

// ── 完整后端 URL（API route 调后端用）──
export function backendApiUrl(path = '') {
  const normalizedPath = ensureLeadingSlash(path)
  const full = normalizedPath.startsWith(API_PREFIX)
    ? normalizedPath
    : `${API_PREFIX}${normalizedPath === '/' ? '' : normalizedPath}`
  return `${backendOrigin()}${full}`
}

// ── 前端相对路径（通过 Next.js rewrite 代理）──
export function publicApiUrl(path = '') {
  const normalizedPath = ensureLeadingSlash(path)
  if (normalizedPath === API_PREFIX || normalizedPath.startsWith(`${API_PREFIX}/`)) {
    return normalizedPath
  }
  return `${API_PREFIX}${normalizedPath === '/' ? '' : normalizedPath}`
}

// ── 浏览器直连后端的流式接口 URL ──
// SSE 当前禁止经过 Next.js Route Handler/rewrite。
// - 显式配置 NEXT_PUBLIC_API_BASE 时，始终直连该浏览器可访问的后端 origin。
// - 本地开发时默认直连 dev.ps1 启动的 FastAPI 18080 端口，绝不能使用前端 origin。
// - 生产同源部署时使用当前 origin；该 origin 必须由 Nginx/网关将 /api 直接路由到
//   FastAPI，不能回落到 Next.js。生产前后端不同源时必须配置 NEXT_PUBLIC_API_BASE。
export function directStreamApiUrl(path = '') {
  const normalizedPath = ensureLeadingSlash(path)
  const fullPath = normalizedPath.startsWith(API_PREFIX)
    ? normalizedPath
    : `${API_PREFIX}${normalizedPath === '/' ? '' : normalizedPath}`
  const explicitBackendOrigin = process.env.NEXT_PUBLIC_API_BASE?.trim()
  const isProductionBrowser =
    typeof window !== 'undefined' && process.env.NODE_ENV === 'production'
  const browserBackendOrigin = explicitBackendOrigin || (
    isProductionBrowser ? window.location.origin : DEFAULT_BACKEND_ORIGIN
  )
  return `${trimTrailingSlash(browserBackendOrigin)}${fullPath}`
}
