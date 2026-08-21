import { expect, test } from '@playwright/test'
import {
  createManualKnowledgeDocument,
  deleteKnowledgeDocument,
  fetchEmbeddingModels,
  fetchKnowledgeBase,
  fetchKnowledgeDocuments,
  fetchKnowledgeProcessRule,
  fetchKnowledgeSegments,
  fetchRerankModels,
  reindexKnowledgeBase,
  updateKnowledgeBase,
  updateKnowledgeProcessRule,
  updateKnowledgeSegment,
  uploadKnowledgeDocument,
} from '../features/knowledge/api/knowledge-detail'

test('knowledge detail API facade keeps paths, methods, cache, headers and bodies', async () => {
  const calls: Array<{ input: RequestInfo | URL; init?: RequestInit }> = []
  const originalFetch = globalThis.fetch
  const form = new FormData()
  form.append('file', new Blob(['baseline']), 'baseline.txt')
  globalThis.fetch = async (input, init) => {
    calls.push({ input, init })
    return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })
  }

  try {
    await fetchKnowledgeBase('kb-1')
    await fetchKnowledgeDocuments('kb-1')
    await uploadKnowledgeDocument('kb-1', form)
    await createManualKnowledgeDocument('kb-1', { name: 'FAQ', content: 'Answer' })
    await deleteKnowledgeDocument('kb-1', 'doc-1')
    await fetchKnowledgeSegments('doc-1')
    await updateKnowledgeSegment('seg-1', { content: 'Updated', keywords: ['key'] })
    await updateKnowledgeSegment('seg-1', { enabled: false })
    await updateKnowledgeBase('kb-1', { name: 'Updated' })
    await updateKnowledgeProcessRule('kb-1', { mode: 'custom', rules: {} })
    await reindexKnowledgeBase('kb-1', { mode: 'custom', rules: {} })
    await fetchEmbeddingModels()
    await fetchRerankModels()
    await fetchKnowledgeProcessRule('kb-1')
  } finally {
    globalThis.fetch = originalFetch
  }

  expect(calls.map(({ input, init }) => [String(input), init?.method, init?.cache])).toEqual([
    ['/api/v1/knowledge-bases/kb-1', undefined, undefined],
    ['/api/v1/knowledge-bases/kb-1/documents', undefined, 'no-store'],
    ['/api/v1/knowledge-bases/kb-1/documents/upload', 'POST', undefined],
    ['/api/v1/knowledge-bases/kb-1/documents/manual', 'POST', undefined],
    ['/api/v1/knowledge-bases/kb-1/documents/doc-1', 'DELETE', undefined],
    ['/api/v1/knowledge-bases/documents/doc-1/segments', undefined, undefined],
    ['/api/v1/knowledge-bases/segments/seg-1', 'PUT', undefined],
    ['/api/v1/knowledge-bases/segments/seg-1', 'PUT', undefined],
    ['/api/v1/knowledge-bases/kb-1', 'PATCH', undefined],
    ['/api/v1/knowledge-bases/kb-1/process-rule', 'PATCH', undefined],
    ['/api/v1/knowledge-bases/kb-1/reindex-all', 'POST', undefined],
    ['/api/v1/model/embedding-models', undefined, undefined],
    ['/api/v1/model/rerank-models', undefined, undefined],
    ['/api/v1/knowledge-bases/kb-1/process-rule', undefined, undefined],
  ])
  expect(calls[2].init?.body).toBe(form)
  expect(calls[3].init).toMatchObject({ headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: 'FAQ', content: 'Answer' }) })
  expect(calls[6].init?.body).toBe(JSON.stringify({ content: 'Updated', keywords: ['key'] }))
  expect(calls[7].init?.body).toBe(JSON.stringify({ enabled: false }))
})
