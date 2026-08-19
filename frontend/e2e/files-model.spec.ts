import { expect, test } from '@playwright/test'
import {
  formatFileSize,
  getDisplayFileItems,
  getFileExtension,
  getFileKind,
  getFileStats,
  getTypeInfo,
  isEditable,
  isFolder,
  typeFilters,
  type FileItem,
} from '@/features/files/model/files'

function file(overrides: Partial<FileItem> = {}): FileItem {
  return {
    id: 'file-1',
    name: 'notes.txt',
    size: 10,
    mime_type: 'text/plain',
    folder_id: null,
    created_at: '2026-08-01T00:00:00Z',
    updated_at: '2026-08-02T00:00:00Z',
    metadata: {},
    ...overrides,
  }
}

test.describe('files pure model', () => {
  test('keeps file size boundaries and extension normalization', () => {
    expect(formatFileSize(0)).toBe('0 B')
    expect(formatFileSize(1023)).toBe('1023 B')
    expect(formatFileSize(1024)).toBe('1.0 KB')
    expect(formatFileSize(1024 * 1024)).toBe('1.0 MB')
    expect(formatFileSize(1024 * 1024 * 1024)).toBe('1.0 GB')
    expect(getFileExtension('Report.PDF')).toBe('pdf')
    expect(getFileExtension('README')).toBe('readme')
  })

  test('keeps kind detection priority and folder semantics', () => {
    const folder = file({ mime_type: '', name: 'folder' })
    expect(isFolder(folder)).toBe(true)
    expect(getFileKind(folder)).toBe('folder')
    expect(getFileKind(file({ mime_type: 'image/png', name: 'image.bin' }))).toBe('image')
    expect(getFileKind(file({ mime_type: 'text/plain', name: 'index.ts' }))).toBe('code')
    expect(getFileKind(file({ mime_type: 'text/plain', name: 'data.json' }))).toBe('data')
    expect(getFileKind(file({ mime_type: 'application/pdf', name: 'report.pdf' }))).toBe('document')
    expect(getFileKind(file({ mime_type: 'application/octet-stream', name: 'archive.zip' }))).toBe('file')
  })

  test('keeps type labels, colors and filter options', () => {
    expect(getTypeInfo(file({ mime_type: 'folder' }))).toEqual({ label: '文件夹', color: '#d97706' })
    expect(getTypeInfo(file({ mime_type: 'application/pdf', name: 'report.pdf' })))
      .toEqual({ label: 'PDF', color: '#dc2626' })
    expect(getTypeInfo(file({ mime_type: 'application/octet-stream', name: 'archive.zip' })))
      .toEqual({ label: '文件', color: '#64748b' })
    expect(typeFilters.map(item => item.value)).toEqual(['all', 'folder', 'document', 'image', 'data', 'code', 'chat'])
  })

  test('keeps editable MIME and extension allowlists', () => {
    expect(isEditable(file({ mime_type: 'folder' }))).toBe(false)
    expect(isEditable(file({ mime_type: 'text/plain', name: 'notes.bin' }))).toBe(true)
    expect(isEditable(file({ mime_type: 'application/json', name: 'data.bin' }))).toBe(true)
    expect(isEditable(file({ mime_type: 'application/octet-stream', name: '.env' }))).toBe(true)
    expect(isEditable(file({ mime_type: 'image/png', name: 'image.png' }))).toBe(false)
  })

  test('filters without mutation and keeps folders ahead of sorted files', () => {
    const source = [
      file({ id: 'b', name: 'b.txt', size: 20, resource_scope: 'personal', metadata: { source: 'chat_attachment' } }),
      file({ id: 'folder', name: 'folder', mime_type: 'folder', size: 0, resource_scope: 'team' }),
      file({ id: 'a', name: 'a.txt', size: 10, resource_scope: undefined }),
    ]
    const originalIds = source.map(item => item.id)

    expect(getDisplayFileItems(source, {
      scopeFilter: 'all',
      typeFilter: 'all',
      sortField: 'name',
      sortOrder: 'asc',
    }).map(item => item.id)).toEqual(['folder', 'a', 'b'])
    expect(source.map(item => item.id)).toEqual(originalIds)
    expect(getDisplayFileItems(source, {
      scopeFilter: 'team',
      typeFilter: 'all',
      sortField: 'size',
      sortOrder: 'desc',
    }).map(item => item.id)).toEqual(['folder', 'a'])
    expect(getDisplayFileItems(source, {
      scopeFilter: 'all',
      typeFilter: 'chat',
      sortField: 'created_at',
      sortOrder: 'desc',
    }).map(item => item.id)).toEqual(['b'])
  })

  test('calculates folder, file and byte statistics from the unfiltered list', () => {
    expect(getFileStats([
      file({ id: 'folder', mime_type: 'folder', size: 999 }),
      file({ id: 'one', size: 10 }),
      file({ id: 'two', size: 0 }),
    ])).toEqual({ folders: 1, regularFiles: 2, totalSize: 10 })
  })
})
