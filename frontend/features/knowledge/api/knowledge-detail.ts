import {
  apiDeleteResponse,
  apiGetResponse,
  apiPatchResponse,
  apiPostFormDataResponse,
  apiPostResponse,
  apiPutResponse,
} from '@/lib/api'

export function fetchKnowledgeBase(knowledgeBaseId: string) {
  return apiGetResponse(`/api/v1/knowledge-bases/${knowledgeBaseId}`)
}

export function fetchKnowledgeDocuments(knowledgeBaseId: string) {
  return apiGetResponse(`/api/v1/knowledge-bases/${knowledgeBaseId}/documents`, { cache: 'no-store' })
}

export function uploadKnowledgeDocument(knowledgeBaseId: string, body: FormData) {
  return apiPostFormDataResponse(`/api/v1/knowledge-bases/${knowledgeBaseId}/documents/upload`, body)
}

export function createManualKnowledgeDocument(knowledgeBaseId: string, body: { name: string; content: string }) {
  return apiPostResponse(`/api/v1/knowledge-bases/${knowledgeBaseId}/documents/manual`, body)
}

export function deleteKnowledgeDocument(knowledgeBaseId: string, documentId: string) {
  return apiDeleteResponse(`/api/v1/knowledge-bases/${knowledgeBaseId}/documents/${documentId}`)
}

export function fetchKnowledgeSegments(documentId: string) {
  return apiGetResponse(`/api/v1/knowledge-bases/documents/${documentId}/segments`)
}

export function updateKnowledgeSegment(segmentId: string, body: { content: string; keywords: string[] } | { enabled: boolean }) {
  return apiPutResponse(`/api/v1/knowledge-bases/segments/${segmentId}`, body)
}

export function updateKnowledgeBase(knowledgeBaseId: string, body: unknown) {
  return apiPatchResponse(`/api/v1/knowledge-bases/${knowledgeBaseId}`, body)
}

export function updateKnowledgeProcessRule(knowledgeBaseId: string, body: unknown) {
  return apiPatchResponse(`/api/v1/knowledge-bases/${knowledgeBaseId}/process-rule`, body)
}

export function reindexKnowledgeBase(knowledgeBaseId: string, body: unknown) {
  return apiPostResponse(`/api/v1/knowledge-bases/${knowledgeBaseId}/reindex-all`, body)
}

export function fetchEmbeddingModels() {
  return apiGetResponse('/api/v1/model/embedding-models')
}

export function fetchRerankModels() {
  return apiGetResponse('/api/v1/model/rerank-models')
}

export function fetchKnowledgeProcessRule(knowledgeBaseId: string) {
  return apiGetResponse(`/api/v1/knowledge-bases/${knowledgeBaseId}/process-rule`)
}
