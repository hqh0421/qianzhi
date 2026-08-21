import { csrfHeaders } from '@/lib/api'

export function fetchKnowledgeBase(knowledgeBaseId: string) {
  return fetch(`/api/v1/knowledge-bases/${knowledgeBaseId}`)
}

export function fetchKnowledgeDocuments(knowledgeBaseId: string) {
  return fetch(`/api/v1/knowledge-bases/${knowledgeBaseId}/documents`, { cache: 'no-store' })
}

export function uploadKnowledgeDocument(knowledgeBaseId: string, body: FormData) {
  return fetch(`/api/v1/knowledge-bases/${knowledgeBaseId}/documents/upload`, {
    method: 'POST',
    headers: csrfHeaders(),
    body,
  })
}

export function createManualKnowledgeDocument(knowledgeBaseId: string, body: { name: string; content: string }) {
  return fetch(`/api/v1/knowledge-bases/${knowledgeBaseId}/documents/manual`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function deleteKnowledgeDocument(knowledgeBaseId: string, documentId: string) {
  return fetch(`/api/v1/knowledge-bases/${knowledgeBaseId}/documents/${documentId}`, { method: 'DELETE' })
}

export function fetchKnowledgeSegments(documentId: string) {
  return fetch(`/api/v1/knowledge-bases/documents/${documentId}/segments`)
}

export function updateKnowledgeSegment(segmentId: string, body: { content: string; keywords: string[] } | { enabled: boolean }) {
  return fetch(`/api/v1/knowledge-bases/segments/${segmentId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function updateKnowledgeBase(knowledgeBaseId: string, body: unknown) {
  return fetch(`/api/v1/knowledge-bases/${knowledgeBaseId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function updateKnowledgeProcessRule(knowledgeBaseId: string, body: unknown) {
  return fetch(`/api/v1/knowledge-bases/${knowledgeBaseId}/process-rule`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function reindexKnowledgeBase(knowledgeBaseId: string, body: unknown) {
  return fetch(`/api/v1/knowledge-bases/${knowledgeBaseId}/reindex-all`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function fetchEmbeddingModels() {
  return fetch('/api/v1/model/embedding-models')
}

export function fetchRerankModels() {
  return fetch('/api/v1/model/rerank-models')
}

export function fetchKnowledgeProcessRule(knowledgeBaseId: string) {
  return fetch(`/api/v1/knowledge-bases/${knowledgeBaseId}/process-rule`)
}
