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
// SSE 当前禁止经过 Next.js Route Handler/rewrite。开发环境默认直连
// scripts/dev.ps1 启动的 18080 端口，部署时由 NEXT_PUBLIC_API_BASE 覆盖。
export function directStreamApiUrl(path = '') {
  const normalizedPath = ensureLeadingSlash(path)
  const fullPath = normalizedPath.startsWith(API_PREFIX)
    ? normalizedPath
    : `${API_PREFIX}${normalizedPath === '/' ? '' : normalizedPath}`
  const browserBackendOrigin = process.env.NEXT_PUBLIC_API_BASE?.trim() || DEFAULT_BACKEND_ORIGIN
  return `${trimTrailingSlash(browserBackendOrigin)}${fullPath}`
}
