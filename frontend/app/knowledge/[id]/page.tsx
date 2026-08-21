'use client'

import { useParams, useSearchParams } from 'next/navigation'
import { useKnowledgeDetailController } from '@/features/knowledge/hooks/use-knowledge-detail-controller'
import {
  CheckCircle2, XCircle, Clock,
  RefreshCw,
} from 'lucide-react'
import { KnowledgeDetailSidebar, KnowledgeDetailTopBar } from '@/features/knowledge/components/knowledge-detail-chrome'
import { KnowledgeDocumentsView } from '@/features/knowledge/components/knowledge-documents-view'
import { KnowledgeSegmentEditModal, KnowledgeSegmentsPanel } from '@/features/knowledge/components/knowledge-segments-view'
import { KnowledgeConfirmModal, KnowledgeManualDocumentModal } from '@/features/knowledge/components/knowledge-modals'
import { KnowledgeSettingsView } from '@/features/knowledge/components/knowledge-settings-view'
import { getInitialKnowledgeDetailTab } from '@/features/knowledge/model/knowledge-detail'
import './page.css'

export default function KnowledgeDetailPage() {
  const params = useParams()
  const searchParams = useSearchParams()
  const kbId = params.id as string
  const {
    kb,
    setKb,
    docs,
    loading,
    tab,
    setTab,
    selDoc,
    setSelDoc,
    segs,
    segsLoading,
    showManual,
    setShowManual,
    manualName,
    setManualName,
    manualContent,
    setManualContent,
    kbName,
    setKbName,
    kbDesc,
    setKbDesc,
    saving,
    docPage,
    setDocPage,
    docTotal,
    docSearch,
    setDocSearch,
    showSegDetail,
    editingSeg,
    editContent,
    setEditContent,
    editKeywords,
    setEditKeywords,
    savingSeg,
    processRule,
    setProcessRule,
    reindexing,
    reindexResult,
    embeddingModels,
    rerankModels,
    parserId,
    setParserId,
    retrievalMethod,
    setRetrievalMethod,
    retrievalTopK,
    setRetrievalTopK,
    retrievalScoreThreshold,
    setRetrievalScoreThreshold,
    retrievalScoreThresholdEnabled,
    setRetrievalScoreThresholdEnabled,
    retrievalRerankEnabled,
    setRetrievalRerankEnabled,
    retrievalRerankModelId,
    setRetrievalRerankModelId,
    retrievalVectorWeight,
    setRetrievalVectorWeight,
    retrievalKeywordWeight,
    setRetrievalKeywordWeight,
    hasUnsavedChanges,
    confirmModal,
    setConfirmModal,
    loadKb,
    loadDocs,
    uploadFileFromToolbar,
    addManual,
    delDoc,
    viewSegs,
    downloadFile,
    openSegDetail,
    closeSegDetail,
    saveSegEdit,
    toggleSegEnabled,
    copySegContent,
    showSaveConfirm,
    loadProcessRule,
    reindexAll,
  } = useKnowledgeDetailController(kbId, getInitialKnowledgeDetailTab(searchParams.get('tab')))

  function badge(s: string) {
    if (s === 'completed') return <span className="kdBadge kdBadgeDone"><CheckCircle2 size={11} /> 可用</span>
    if (s === 'processing') return <span className="kdBadge kdBadgeProcessing"><RefreshCw size={11} /> 处理中</span>
    if (s === 'pending') return <span className="kdBadge kdBadgePending"><Clock size={11} /> 等待中</span>
    if (s === 'error') return <span className="kdBadge kdBadgeError"><XCircle size={11} /> 错误</span>
    return <span>{s}</span>
  }

  // 过滤文档列表
  const filteredDocs = docSearch.trim()
    ? docs.filter(doc => doc.name.toLowerCase().includes(docSearch.toLowerCase()))
    : docs
  const selectedStrategy = processRule.rules.strategy || 'recursive'
  const showRuleSeparator = selectedStrategy === 'recursive'
  const showRuleChunkSize = ['fixed_size', 'sentence', 'paragraph', 'recursive', 'semantic', 'late_chunking', 'sliding_window'].includes(selectedStrategy)
  const showRuleOverlap = ['fixed_size', 'sentence', 'paragraph', 'recursive'].includes(selectedStrategy)

  if (!kb) return <div className="kdLoader"><div className="kbSpinner" /></div>

  return (
    <div className="kbDetailPage">
      <KnowledgeDetailTopBar knowledgeBase={kb} />

      <div className="kdMainLayout">
        <KnowledgeDetailSidebar
          knowledgeBaseId={kbId}
          tab={tab}
          onSelectDocuments={() => { setTab('documents'); setSelDoc(null) }}
          onSelectSettings={() => setTab('settings')}
        />

        {/* Main Content */}
        <div className="kdContentArea">
          {tab === 'documents' && (
            <KnowledgeDocumentsView
              knowledgeBaseId={kbId}
              knowledgeBase={kb}
              search={docSearch}
              onSearchChange={setDocSearch}
              onUpload={uploadFileFromToolbar}
              onOpenManual={() => setShowManual(true)}
              loading={loading}
              documents={filteredDocs}
              renderStatus={badge}
              onViewSegments={viewSegs}
              onDownload={downloadFile}
              onDelete={delDoc}
              total={docTotal}
              page={docPage}
              onPreviousPage={() => { setDocPage(p => p - 1); loadDocs(true) }}
              onNextPage={() => { setDocPage(p => p + 1); loadDocs(true) }}
            />
          )}

          {tab === 'settings' && (
            <KnowledgeSettingsView
              kb={kb}
              setKb={setKb}
              kbName={kbName}
              setKbName={setKbName}
              kbDesc={kbDesc}
              setKbDesc={setKbDesc}
              embeddingModels={embeddingModels}
              rerankModels={rerankModels}
              parserId={parserId}
              setParserId={setParserId}
              processRule={processRule}
              setProcessRule={setProcessRule}
              selectedStrategy={selectedStrategy}
              showRuleSeparator={showRuleSeparator}
              showRuleChunkSize={showRuleChunkSize}
              showRuleOverlap={showRuleOverlap}
              retrievalMethod={retrievalMethod}
              setRetrievalMethod={setRetrievalMethod}
              retrievalTopK={retrievalTopK}
              setRetrievalTopK={setRetrievalTopK}
              retrievalScoreThreshold={retrievalScoreThreshold}
              setRetrievalScoreThreshold={setRetrievalScoreThreshold}
              retrievalScoreThresholdEnabled={retrievalScoreThresholdEnabled}
              setRetrievalScoreThresholdEnabled={setRetrievalScoreThresholdEnabled}
              retrievalRerankEnabled={retrievalRerankEnabled}
              setRetrievalRerankEnabled={setRetrievalRerankEnabled}
              retrievalRerankModelId={retrievalRerankModelId}
              setRetrievalRerankModelId={setRetrievalRerankModelId}
              retrievalVectorWeight={retrievalVectorWeight}
              setRetrievalVectorWeight={setRetrievalVectorWeight}
              retrievalKeywordWeight={retrievalKeywordWeight}
              setRetrievalKeywordWeight={setRetrievalKeywordWeight}
              reindexing={reindexing}
              reindexResult={reindexResult}
              reindexAll={reindexAll}
              hasUnsavedChanges={hasUnsavedChanges}
              saving={saving}
              showSaveConfirm={showSaveConfirm}
              loadKb={loadKb}
              loadProcessRule={loadProcessRule}
            />
          )}
        </div>

        {selDoc && (
          <KnowledgeSegmentsPanel
            document={selDoc}
            segments={segs}
            loading={segsLoading}
            onClose={() => setSelDoc(null)}
            onEdit={openSegDetail}
            onToggle={toggleSegEnabled}
            onCopy={copySegContent}
          />
        )}
      </div>

      {showManual && (
        <KnowledgeManualDocumentModal
          name={manualName}
          content={manualContent}
          onNameChange={setManualName}
          onContentChange={setManualContent}
          onDismiss={() => setShowManual(false)}
          onCancel={() => { setShowManual(false); setManualName(''); setManualContent('') }}
          onAdd={addManual}
        />
      )}
      {showSegDetail && editingSeg && (
        <KnowledgeSegmentEditModal
          segment={editingSeg}
          documentName={selDoc?.name}
          content={editContent}
          keywords={editKeywords}
          saving={savingSeg}
          onContentChange={setEditContent}
          onKeywordsChange={setEditKeywords}
          onClose={closeSegDetail}
          onSave={saveSegEdit}
        />
      )}
      {confirmModal.open && (
        <KnowledgeConfirmModal
          modal={confirmModal}
          onDismiss={() => setConfirmModal((current) => ({ ...current, open: false }))}
          onSecondary={() => {
            setConfirmModal((current) => ({ ...current, open: false }))
            if (confirmModal.onSecondary) confirmModal.onSecondary()
          }}
          onConfirm={() => {
            setConfirmModal((current) => ({ ...current, open: false }))
            if (confirmModal.onConfirm) confirmModal.onConfirm()
          }}
        />
      )}
    </div>
  )
}