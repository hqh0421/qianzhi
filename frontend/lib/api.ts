/**
 * API 请求封装 — 对齐 Dify service/base.ts 模式
 *
 * 前端统一用 apiGet/apiPost/apiPut/apiDelete，
 * 自动处理 Content-Type、JSON 解析、错误提取。
 */

import { publicApiUrl } from '@/lib/api-config'

const AUTH_REFRESH_TIMEOUT = 8_000
const PUBLIC_AUTH_PATHS = new Set(['/auth/login', '/auth/register', '/auth/refresh', '/auth/password/forgot', '/auth/password/reset'])
let refreshPromise: Promise<boolean> | null = null
const inFlightGetRequests = new Map<string, Promise<unknown>>()

type ApiAuthMode = 'required' | 'optional' | 'none'

type ApiRequestOptions = {
  signal?: AbortSignal
  headers?: Record<string, string>
  auth?: ApiAuthMode
  cache?: RequestCache
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly body?: unknown,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

function readCookie(name: string): string {
  if (typeof document === 'undefined') return ''
  const prefix = `${name}=`
  const item = document.cookie.split('; ').find((part) => part.startsWith(prefix))
  return item ? decodeURIComponent(item.slice(prefix.length)) : ''
}

export function csrfHeaders(): Record<string, string> {
  const token = readCookie('qianzhi_csrf_token')
  return token ? { 'X-CSRF-Token': token } : {}
}

function buildHeaders(hasBody: boolean, extra?: Record<string, string>, method = 'GET'): Record<string, string> {
  const headers: Record<string, string> = {}
  if (hasBody) headers['Content-Type'] = 'application/json'
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('qianzhi_auth_token')
    const workspaceId = localStorage.getItem('qianzhi_workspace_id')
    if (token) headers.Authorization = `Bearer ${token}`
    if (workspaceId) headers['X-Workspace-ID'] = workspaceId
    if (!['GET', 'HEAD', 'OPTIONS'].includes(method.toUpperCase())) {
      const csrf = csrfHeaders()['X-CSRF-Token']
      if (csrf) headers['X-CSRF-Token'] = csrf
    }
  }
  if (extra) {
    for (const [k, v] of Object.entries(extra)) {
      if (v !== undefined) headers[k] = v
    }
  }
  return headers
}

function needsCsrf(method: string): boolean {
  return !['GET', 'HEAD', 'OPTIONS'].includes(method.toUpperCase())
}

async function ensureCsrfCookie(method: string, authMode: 'required' | 'optional' | 'none', path: string): Promise<void> {
  if (
    typeof window === 'undefined'
    || authMode === 'none'
    || path === '/auth/refresh'
    || !needsCsrf(method)
    || readCookie('qianzhi_csrf_token')
  ) return

  refreshPromise ??= refreshSession().finally(() => { refreshPromise = null })
  await refreshPromise
}

function extractMessage(body: unknown, fallback: string): string {
  if (body && typeof body === 'object') {
    const rec = body as Record<string, unknown>
    const msg = rec.message ?? rec.error ?? rec.detail
    if (typeof msg === 'string' && msg) return msg
  }
  return fallback
}

async function requestResponse(
  method: string,
  path: string,
  body?: BodyInit,
  options?: ApiRequestOptions,
  jsonBody = false,
  omitGetMethod = false,
): Promise<Response> {
  const url = publicApiUrl(path)
  const hasBody = body !== undefined && method !== 'GET'
  const authMode = options?.auth ?? (PUBLIC_AUTH_PATHS.has(path) ? 'none' : 'required')

  await ensureCsrfCookie(method, authMode, path)

  let response = await fetch(url, {
    method: omitGetMethod && method === 'GET' ? undefined : method,
    headers: buildHeaders(hasBody && jsonBody, options?.headers, method),
    body: hasBody ? body : undefined,
    signal: options?.signal,
    cache: options?.cache,
    credentials: 'include',
  })

  if (response.status === 401 && authMode !== 'none' && path !== '/auth/refresh' && typeof window !== 'undefined') {
    refreshPromise ??= refreshSession().finally(() => { refreshPromise = null })
    if (await refreshPromise) {
      response = await fetch(url, {
        method: omitGetMethod && method === 'GET' ? undefined : method,
        headers: buildHeaders(hasBody && jsonBody, options?.headers, method),
        body: hasBody ? body : undefined,
        signal: options?.signal,
        cache: options?.cache,
        credentials: 'include',
      })
    } else if (authMode === 'required') {
      clearLegacyAuthStorage()
      const current = `${window.location.pathname}${window.location.search}`
      const target = current.startsWith('/login') ? '/login' : `/login?next=${encodeURIComponent(current)}`
      window.location.replace(target)
    }
  }
  return response
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  options?: ApiRequestOptions,
): Promise<T> {
  const hasBody = body !== undefined && method !== 'GET'
  const response = await requestResponse(
    method,
    path,
    hasBody ? JSON.stringify(body) : undefined,
    options,
    hasBody,
  )
  const text = await response.text()

  if (response.status === 204) return undefined as T

  // 后端未启动或返回 HTML 错误页时，给出友好提示
  const contentType = response.headers.get('content-type') || ''
  if (!contentType.includes('application/json')) {
    if (!response.ok) {
      throw new ApiError(response.status, `后端服务不可用 (${response.status})`, text)
    }
    throw new ApiError(response.status, '后端返回了非 JSON 响应，请检查后端服务是否正常运行', text)
  }

  const parsed = text ? JSON.parse(text) : undefined

  if (!response.ok) {
    throw new ApiError(
      response.status,
      extractMessage(parsed, `请求失败 (${response.status})`),
      parsed,
    )
  }

  return parsed as T
}

function clearLegacyAuthStorage() {
  localStorage.removeItem('qianzhi_auth_token')
  localStorage.removeItem('qianzhi_refresh_token')
  localStorage.removeItem('qianzhi_workspace_id')
}

async function refreshSession(): Promise<boolean> {
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), AUTH_REFRESH_TIMEOUT)
  try {
    const legacyRefreshToken = localStorage.getItem('qianzhi_refresh_token')
    let response = await fetch(publicApiUrl('/auth/refresh'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal: controller.signal,
      credentials: 'include',
    })
    // Prefer the HttpOnly cookie. Only fall back once for pre-cookie sessions.
    if (!response.ok && legacyRefreshToken) {
      response = await fetch(publicApiUrl('/auth/refresh'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: legacyRefreshToken }),
        signal: controller.signal,
        credentials: 'include',
      })
    }
    if (!response.ok) return false

    const auth = await response.json() as { workspaces?: Array<{ id: string }> }
    localStorage.removeItem('qianzhi_auth_token')
    localStorage.removeItem('qianzhi_refresh_token')
    if (!localStorage.getItem('qianzhi_workspace_id') && auth.workspaces?.[0])
      localStorage.setItem('qianzhi_workspace_id', auth.workspaces[0].id)
    return true
  } catch {
    // Session probing must always settle. A slow or unavailable auth service
    // is treated as an expired session instead of blocking the whole UI.
    return false
  } finally {
    window.clearTimeout(timeout)
  }
}

// ── 便捷方法（对齐 Dify get/post/put/del）──

export function apiGet<T>(path: string, options?: { signal?: AbortSignal; auth?: 'required' | 'optional' | 'none' }): Promise<T> {
  // A caller-owned signal cannot safely be shared because one component aborting
  // would cancel every subscriber. Signal-less GETs can share the same in-flight
  // promise, which removes Strict Mode and concurrent-component duplicates.
  if (options?.signal) return request<T>('GET', path, undefined, options)

  const workspaceId = typeof window === 'undefined'
    ? ''
    : localStorage.getItem('qianzhi_workspace_id') || ''
  const key = `${options?.auth ?? 'required'}:${workspaceId}:${path}`
  const existing = inFlightGetRequests.get(key)
  if (existing) return existing as Promise<T>

  let pending: Promise<T>
  pending = request<T>('GET', path, undefined, options).finally(() => {
    if (inFlightGetRequests.get(key) === pending) inFlightGetRequests.delete(key)
  })
  inFlightGetRequests.set(key, pending)
  return pending
}

export function apiPost<T>(
  path: string,
  body?: unknown,
  options?: { signal?: AbortSignal; headers?: Record<string, string>; auth?: 'required' | 'optional' | 'none' },
): Promise<T> {
  return request<T>('POST', path, body, options)
}

export function apiPut<T>(
  path: string,
  body?: unknown,
  options?: { signal?: AbortSignal; auth?: 'required' | 'optional' | 'none' },
): Promise<T> {
  return request<T>('PUT', path, body, options)
}

export function apiPatch<T>(path: string, body?: unknown, options?: { signal?: AbortSignal; auth?: 'required' | 'optional' | 'none' }): Promise<T> {
  return request<T>('PATCH', path, body, options)
}

export function apiDelete<T>(path: string, options?: { signal?: AbortSignal; auth?: 'required' | 'optional' | 'none' }): Promise<T> {
  return request<T>('DELETE', path, undefined, options)
}

// Raw-response helpers keep legacy callers that inspect ok/status/body on the
// shared auth, workspace, CSRF, and refresh transport instead of using fetch.
export function apiGetResponse(path: string, options?: ApiRequestOptions): Promise<Response> {
  return requestResponse('GET', path, undefined, options, false, true)
}

export function apiPostResponse(path: string, body?: unknown, options?: ApiRequestOptions): Promise<Response> {
  const hasBody = body !== undefined
  return requestResponse('POST', path, hasBody ? JSON.stringify(body) : undefined, options, hasBody)
}

export function apiPostFormDataResponse(path: string, body: FormData, options?: ApiRequestOptions): Promise<Response> {
  return requestResponse('POST', path, body, options)
}

export function apiPutResponse(path: string, body?: unknown, options?: ApiRequestOptions): Promise<Response> {
  const hasBody = body !== undefined
  return requestResponse('PUT', path, hasBody ? JSON.stringify(body) : undefined, options, hasBody)
}

export function apiPatchResponse(path: string, body?: unknown, options?: ApiRequestOptions): Promise<Response> {
  const hasBody = body !== undefined
  return requestResponse('PATCH', path, hasBody ? JSON.stringify(body) : undefined, options, hasBody)
}

export function apiDeleteResponse(path: string, options?: ApiRequestOptions): Promise<Response> {
  return requestResponse('DELETE', path, undefined, options)
}

export async function apiPostBlob(path: string, body?: unknown, options?: ApiRequestOptions): Promise<Blob> {
  const response = await apiPostResponse(path, body, options)
  if (!response.ok) {
    const text = await response.text()
    const contentType = response.headers.get('content-type') || ''
    let parsed: unknown
    if (contentType.includes('application/json') && text) {
      try {
        parsed = JSON.parse(text)
      } catch {
        parsed = undefined
      }
    }
    throw new ApiError(
      response.status,
      extractMessage(parsed, `请求失败 (${response.status})`),
      parsed ?? text,
    )
  }
  return response.blob()
}

// ── SSE 流式（对齐 Dify ssePost）──

export interface SseCallbacks {
  onMessage?: (chunk: string, isFirst: boolean) => void
  onEvent?: (event: string, data: Record<string, unknown>) => void
  onDone?: () => void
  onError?: (msg: string) => void
  getAbortController?: (ac: AbortController) => void
}

export async function apiSsePost(
  path: string,
  body: unknown,
  callbacks: SseCallbacks,
): Promise<void> {
  const ac = new AbortController()
  callbacks.getAbortController?.(ac)

  const url = publicApiUrl(path)
  const response = await fetch(url, {
    method: 'POST',
    headers: buildHeaders(true, undefined, 'POST'),
    body: JSON.stringify(body),
    signal: ac.signal,
    credentials: 'include',
  })

  if (!response.ok) {
    const text = await response.text()
    const contentType = response.headers.get('content-type') || ''
    if (!contentType.includes('application/json')) {
      callbacks.onError?.(`后端服务不可用 (${response.status})`)
    } else {
      const parsed = text ? JSON.parse(text) : undefined
      callbacks.onError?.(extractMessage(parsed, `流式请求失败 (${response.status})`))
    }
    return
  }

  const reader = response.body?.getReader()
  if (!reader) {
    callbacks.onError?.('无法读取响应流')
    return
  }

  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let isFirst = true

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop()!

    for (const line of lines) {
      if (!line.startsWith('data: ')) continue
      const raw = line.slice(6)
      try {
        const data = JSON.parse(raw)
        if (data.event) {
          callbacks.onEvent?.(data.event, data)
        }
        if (data.event === 'message' || data.event === 'agent_message') {
          callbacks.onMessage?.(data.answer ?? '', isFirst)
          isFirst = false
        }
      } catch {
        // JSON 解析失败，忽略（可能是截断的 chunk）
      }
    }
  }

  callbacks.onDone?.()
}
