/**
 * API 请求封装 — 对齐 Dify service/base.ts 模式
 *
 * 前端统一用 apiGet/apiPost/apiPut/apiDelete，
 * 自动处理 Content-Type、JSON 解析、错误提取。
 */

import { publicApiUrl } from '@/lib/api-config'

const TIME_OUT = 120_000

export interface ApiError {
  status: number
  message: string
  body?: unknown
}

function buildHeaders(hasBody: boolean, extra?: Record<string, string>): Headers {
  const h = new Headers()
  if (hasBody) h.set('Content-Type', 'application/json')
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('qianzhi_auth_token')
    const workspaceId = localStorage.getItem('qianzhi_workspace_id')
    if (token) h.set('Authorization', `Bearer ${token}`)
    if (workspaceId) h.set('X-Workspace-ID', workspaceId)
  }
  if (extra) {
    for (const [k, v] of Object.entries(extra)) {
      if (v !== undefined) h.set(k, v)
    }
  }
  return h
}

function extractMessage(body: unknown, fallback: string): string {
  if (body && typeof body === 'object') {
    const rec = body as Record<string, unknown>
    const msg = rec.message ?? rec.error ?? rec.detail
    if (typeof msg === 'string' && msg) return msg
  }
  return fallback
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  options?: { signal?: AbortSignal; headers?: Record<string, string> },
): Promise<T> {
  const url = publicApiUrl(path)
  const hasBody = body !== undefined && method !== 'GET'

  let response = await fetch(url, {
    method,
    headers: buildHeaders(hasBody, options?.headers),
    body: hasBody ? JSON.stringify(body) : undefined,
    signal: options?.signal,
  })

  if (response.status === 401 && path !== '/auth/refresh' && typeof window !== 'undefined') {
    const refreshToken = localStorage.getItem('qianzhi_refresh_token')
    if (refreshToken) {
      const refreshed = await fetch(publicApiUrl('/auth/refresh'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: refreshToken }) })
      if (refreshed.ok) {
        const auth = await refreshed.json() as { access_token: string; refresh_token: string; workspaces: Array<{ id: string }> }
        localStorage.setItem('qianzhi_auth_token', auth.access_token)
        localStorage.setItem('qianzhi_refresh_token', auth.refresh_token)
        if (!localStorage.getItem('qianzhi_workspace_id') && auth.workspaces[0]) localStorage.setItem('qianzhi_workspace_id', auth.workspaces[0].id)
        response = await fetch(url, { method, headers: buildHeaders(hasBody, options?.headers), body: hasBody ? JSON.stringify(body) : undefined, signal: options?.signal })
      } else {
        localStorage.removeItem('qianzhi_auth_token'); localStorage.removeItem('qianzhi_refresh_token'); localStorage.removeItem('qianzhi_workspace_id')
        window.location.assign('/login')
      }
    }
  }
  const text = await response.text()

  // 后端未启动或返回 HTML 错误页时，给出友好提示
  const contentType = response.headers.get('content-type') || ''
  if (!contentType.includes('application/json')) {
    if (!response.ok) {
      throw {
        status: response.status,
        message: `后端服务不可用 (${response.status})`,
        body: text,
      } satisfies ApiError
    }
    throw {
      status: response.status,
      message: '后端返回了非 JSON 响应，请检查后端服务是否正常运行',
      body: text,
    } satisfies ApiError
  }

  const parsed = text ? JSON.parse(text) : undefined

  if (!response.ok) {
    throw {
      status: response.status,
      message: extractMessage(parsed, `请求失败 (${response.status})`),
      body: parsed,
    } satisfies ApiError
  }

  return parsed as T
}

// ── 便捷方法（对齐 Dify get/post/put/del）──

export function apiGet<T>(path: string, options?: { signal?: AbortSignal }): Promise<T> {
  return request<T>('GET', path, undefined, options)
}

export function apiPost<T>(
  path: string,
  body?: unknown,
  options?: { signal?: AbortSignal; headers?: Record<string, string> },
): Promise<T> {
  return request<T>('POST', path, body, options)
}

export function apiPut<T>(
  path: string,
  body?: unknown,
  options?: { signal?: AbortSignal },
): Promise<T> {
  return request<T>('PUT', path, body, options)
}

export function apiPatch<T>(path: string, body?: unknown, options?: { signal?: AbortSignal }): Promise<T> {
  return request<T>('PATCH', path, body, options)
}

export function apiDelete<T>(path: string, options?: { signal?: AbortSignal }): Promise<T> {
  return request<T>('DELETE', path, undefined, options)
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
    headers: buildHeaders(true),
    body: JSON.stringify(body),
    signal: ac.signal,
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
