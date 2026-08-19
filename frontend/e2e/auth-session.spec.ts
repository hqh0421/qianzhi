import { expect, test } from '@playwright/test'
import { DEFAULT_AUTHENTICATED_PATH, safeNextPath } from '@/lib/auth-session'

test.describe('authenticated landing path', () => {
  test('uses the new-chat subroute for an absent or root next path', () => {
    expect(DEFAULT_AUTHENTICATED_PATH).toBe('/chat/new')
    expect(safeNextPath(null)).toBe('/chat/new')
    expect(safeNextPath('')).toBe('/chat/new')
    expect(safeNextPath('/')).toBe('/chat/new')
  })

  test('preserves safe non-root application deep links', () => {
    expect(safeNextPath('/files')).toBe('/files')
    expect(safeNextPath('/?workflowId=workflow-1')).toBe('/?workflowId=workflow-1')
    expect(safeNextPath('/chat/new?source=login')).toBe('/chat/new?source=login')
  })

  test('rejects external, protocol-relative and login loops', () => {
    expect(safeNextPath('https://example.test')).toBe('/chat/new')
    expect(safeNextPath('//example.test')).toBe('/chat/new')
    expect(safeNextPath('/login')).toBe('/chat/new')
    expect(safeNextPath('/login?next=/files')).toBe('/chat/new')
  })

  test('keeps an explicit caller fallback', () => {
    expect(safeNextPath('/', '/fallback')).toBe('/fallback')
    expect(safeNextPath('/files', '/fallback')).toBe('/files')
  })
})
