'use client'

export function safeJsonParse(input: string, fallback: Record<string, unknown> = {}) {
  const trimmed = input.trim()
  if (!trimmed) return fallback
  const parsed = JSON.parse(trimmed)
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('请输入 JSON 对象，例如 {"Authorization":"Bearer xxx"}')
  }
  return parsed as Record<string, unknown>
}

export function formatJson(value: Record<string, unknown> | undefined) {
  if (!value || Object.keys(value).length === 0) return '{}'
  return JSON.stringify(value, null, 2)
}
