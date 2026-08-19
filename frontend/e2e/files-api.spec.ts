import { expect, test } from '@playwright/test'
import { filePaths } from '@/features/files/api/files'

test.describe('files API paths', () => {
  test('keeps list query names, order and optional values', () => {
    expect(filePaths.list(null, '')).toBe('/api/v1/files/workspace/list?limit=300')
    expect(filePaths.list('folder 1', 'notes here'))
      .toBe('/api/v1/files/workspace/list?limit=300&folder_id=folder+1&search=notes+here')
  })

  test('keeps upload query and create endpoints', () => {
    expect(filePaths.upload(null)).toBe('/api/v1/files/workspace/upload')
    expect(filePaths.upload('folder 1')).toBe('/api/v1/files/workspace/upload?folder_id=folder+1')
    expect(filePaths.create).toBe('/api/v1/files/workspace/create')
    expect(filePaths.folder).toBe('/api/v1/files/workspace/folder')
  })

  test('keeps item, content and download endpoints', () => {
    expect(filePaths.file('file-1')).toBe('/api/v1/files/workspace/file-1')
    expect(filePaths.content('file-1')).toBe('/api/v1/files/workspace/file-1/content')
    expect(filePaths.download('file-1')).toBe('/api/v1/files/workspace/file-1/download')
  })
})
