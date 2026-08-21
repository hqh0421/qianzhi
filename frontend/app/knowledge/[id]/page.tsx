'use client'

import { useEffect, useState, useCallback, useRef } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import {
  CheckCircle2, XCircle, Clock,
  RefreshCw,
} from 'lucide-react'
import { KnowledgeDetailSidebar, KnowledgeDetailTopBar } from '@/features/knowledge/components/knowledge-detail-chrome'
import { KnowledgeDocumentsView } from '@/features/knowledge/components/knowledge-documents-view'
import { KnowledgeSegmentEditModal, KnowledgeSegmentsPanel } from '@/features/knowledge/components/knowledge-segments-view'
import { KnowledgeConfirmModal, KnowledgeManualDocumentModal } from '@/features/knowledge/components/knowledge-modals'
import { KnowledgeSettingsView } from '@/features/knowledge/components/knowledge-settings-view'
import type { KnowledgeConfirmModalState } from '@/features/knowledge/components/knowledge-modals'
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
} from '@/features/knowledge/api/knowledge-detail'
import {
  getInitialKnowledgeDetailTab,
  shouldPollKnowledgeDocuments,
} from '@/features/knowledge/model/knowledge-detail'
import type {
  KnowledgeBase,
  KnowledgeDetailTab as Tab,
  KnowledgeDocument as Doc,
  KnowledgeModelConfigItem as ModelConfigItem,
  KnowledgeSegment as Seg,
  KnowledgeProcessRule,
  KnowledgeReindexResult,
} from '@/features/knowledge/model/knowledge-detail'
import './page.css'

export default function KnowledgeDetailPage() {
  const params = useParams()
  const searchParams = useSearchParams()
  const kbId = params.id as string
  const [kb, setKb] = useState<KnowledgeBase | null>(null)
  const [docs, setDocs] = useState<Doc[]>([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [tab, setTab] = useState<Tab>(getInitialKnowledgeDetailTab(searchParams.get('tab')))
  const [selDoc, setSelDoc] = useState<Doc | null>(null)
  const [segs, setSegs] = useState<Seg[]>([])
  const [segsLoading, setSegsLoading] = useState(false)
  const [showManual, setShowManual] = useState(false)
  const [manualName, setManualName] = useState('')
  const [manualContent, setManualContent] = useState('')
  const [kbName, setKbName] = useState('')
  const [kbDesc, setKbDesc] = useState('')
  const [saving, setSaving] = useState(false)
  const [polling, setPolling] = useState(false)
  const [docPage, setDocPage] = useState(1)
  const [docTotal, setDocTotal] = useState(0)

  // 文档搜索
  const [docSearch, setDocSearch] = useState('')

  // 分块详情视图
  const [showSegDetail, setShowSegDetail] = useState(false)
  const [editingSeg, setEditingSeg] = useState<Seg | null>(null)
  const [editContent, setEditContent] = useState('')
  const [editKeywords, setEditKeywords] = useState('')
  const [savingSeg, setSavingSeg] = useState(false)

  // 分段配置（对标 RAGFlow parser_config）
  const [processRule, setProcessRule] = useState<KnowledgeProcessRule>({
    mode: 'custom',
    rules: { chunk_token_num: 1500, chunk_overlap: 100, separator: '\n', strategy: 'recursive', similarity_threshold: .75, window_step: 400, parent_chunk_size: 2000, child_chunk_size: 400 },
  })

  // Reindex
  const [reindexing, setReindexing] = useState(false)
  const [reindexResult, setReindexResult] = useState<KnowledgeReindexResult | null>(null)

  // 设置页状态
  const [embeddingModels, setEmbeddingModels] = useState<ModelConfigItem[]>([])
  const [rerankModels, setRerankModels] = useState<ModelConfigItem[]>([])
  // 解析器选择
  const [parserId, setParserId] = useState('paddle_ocr')

  // 检索配置（可编辑）
  const [retrievalMethod, setRetrievalMethod] = useState('hybrid_search')
  const [retrievalTopK, setRetrievalTopK] = useState(5)
  const [retrievalScoreThreshold, setRetrievalScoreThreshold] = useState(0.0)
  const [retrievalScoreThresholdEnabled, setRetrievalScoreThresholdEnabled] = useState(false)
  const [retrievalRerankEnabled, setRetrievalRerankEnabled] = useState(false)
  const [retrievalRerankModelId, setRetrievalRerankModelId] = useState('')
  const [retrievalVectorWeight, setRetrievalVectorWeight] = useState(0.7)
  const [retrievalKeywordWeight, setRetrievalKeywordWeight] = useState(0.3)

  // 未保存修改跟踪
  const [initialState, setInitialState] = useState<Record<string, any>>({})
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false)

  // 确认弹窗状态
  const [confirmModal, setConfirmModal] = useState<KnowledgeConfirmModalState>({
    open: false, title: '', message: '', type: 'success',
  })



  const loadKb = useCallback(async () => {
    try { const r = await fetchKnowledgeBase(kbId); if (r.ok) { const d = await r.json(); setKb(d); setKbName(d.name); setKbDesc(d.description);
      // 初始化解析器
      setParserId(d.parser_id || 'paddle_ocr')
      // 初始化检索配置
      const rc = d.retrieval_config || {}
      const initRetrievalMethod = rc.retrieval_method || 'hybrid_search'
      const initTopK = rc.top_k || 5
      const initThreshold = rc.score_threshold || 0.0
      const initThresholdEnabled = rc.score_threshold_enabled || false
      const initVectorWeight = rc.vector_weight || 0.7
      const initKeywordWeight = rc.keyword_weight || 0.3
      const initRerankEnabled = rc.reranking?.reranking_enabled || false
      const initRerankModelId = rc.reranking?.reranking_model_id || ''
      setRetrievalMethod(initRetrievalMethod)
      setRetrievalTopK(initTopK)
      setRetrievalScoreThreshold(initThreshold)
      setRetrievalScoreThresholdEnabled(initThresholdEnabled)
      setRetrievalVectorWeight(initVectorWeight)
      setRetrievalKeywordWeight(initKeywordWeight)
      if (initRerankEnabled) {
        setRetrievalRerankEnabled(true)
        setRetrievalRerankModelId(initRerankModelId)
      }
      // 记录初始状态，用于检测未保存修改
      setInitialState({
        name: d.name, description: d.description,
        parser_id: d.parser_id || 'paddle_ocr',
        indexing_technique: d.indexing_technique,
        embedding_model: d.embedding_model,
        retrieval_method: initRetrievalMethod, top_k: initTopK,
        score_threshold: initThreshold, score_threshold_enabled: initThresholdEnabled,
        vector_weight: initVectorWeight, keyword_weight: initKeywordWeight,
        rerank_enabled: initRerankEnabled, rerank_model_id: initRerankModelId,
      })
      // 重置未保存标记
      setHasUnsavedChanges(false)
    } } catch {}
  }, [kbId])
  const loadDocs = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    try {
      const r = await fetchKnowledgeDocuments(kbId)
      const d = await r.json()
      setDocs(d.items || [])
      setDocTotal(d.total || 0)
    } catch {} finally {
      if (!silent) setLoading(false)
    }
  }, [kbId])

  useEffect(() => { loadKb(); loadDocs() }, [loadKb, loadDocs])

  useEffect(() => {
    const shouldPoll = shouldPollKnowledgeDocuments(docs)
    setPolling(shouldPoll)
    if (!shouldPoll) return
    const timer = window.setInterval(() => { loadDocs(true) }, 2000)
    return () => window.clearInterval(timer)
  }, [docs, loadDocs])

  // 切换到设置页时加载分段配置和模型列表
  useEffect(() => {
    if (tab === 'settings') {
      loadProcessRule()
      loadEmbeddingModels()
      loadRerankModels()
    }
  }, [tab])

  // 当 kb 和模型列表都加载完成后，自动选择默认模型（仅首次加载时）
  const [embeddingModelInitialized, setEmbeddingModelInitialized] = useState(false)
  const prevEmbeddingModel = useRef<string>('')
  useEffect(() => { setEmbeddingModelInitialized(false); prevEmbeddingModel.current = '' }, [kbId])
  useEffect(() => {
    if (tab !== 'settings' || !kb || embeddingModels.length === 0) return
    const currentModel = embeddingModels.find(m => m.model === kb.embedding_model)
    if (!currentModel && !embeddingModelInitialized) {
      const defaultModel = embeddingModels.find(m => m.is_default) || embeddingModels[0]
      setKb(prev => prev ? { ...prev, embedding_model: defaultModel.model, embedding_provider: defaultModel.provider } : prev)
    }
    setEmbeddingModelInitialized(true)
  }, [tab, kb, embeddingModels])

  // 跟踪未保存修改
  useEffect(() => {
    if (!initialState.name) return
    const processRuleChanged = (
      !initialState.process_rule ||
      JSON.stringify(processRule) !== JSON.stringify(initialState.process_rule)
    )
    const changed = (
      kbName !== initialState.name ||
      kbDesc !== initialState.description ||
      parserId !== initialState.parser_id ||
      kb?.indexing_technique !== initialState.indexing_technique ||
      kb?.embedding_model !== initialState.embedding_model ||
      retrievalMethod !== initialState.retrieval_method ||
      retrievalTopK !== initialState.top_k ||
      retrievalScoreThresholdEnabled !== initialState.score_threshold_enabled ||
      retrievalScoreThreshold !== initialState.score_threshold ||
      retrievalVectorWeight !== initialState.vector_weight ||
      retrievalKeywordWeight !== initialState.keyword_weight ||
      retrievalRerankEnabled !== initialState.rerank_enabled ||
      retrievalRerankModelId !== initialState.rerank_model_id ||
      processRuleChanged
    )
    setHasUnsavedChanges(changed)
  }, [kbName, kbDesc, parserId, kb?.indexing_technique, kb?.embedding_model,
      retrievalMethod, retrievalTopK, retrievalScoreThresholdEnabled, retrievalScoreThreshold,
      retrievalVectorWeight, retrievalKeywordWeight, retrievalRerankEnabled, retrievalRerankModelId,
      processRule, initialState])

  // 嵌入模型变更时自动保存
  useEffect(() => {
    if (!kb || !embeddingModelInitialized || !prevEmbeddingModel.current) {
      if (kb) prevEmbeddingModel.current = kb.embedding_model || ''
      return
    }
    if (kb.embedding_model && kb.embedding_model !== prevEmbeddingModel.current) {
      prevEmbeddingModel.current = kb.embedding_model
      const hasIndexedDocs = docs.some(d => d.status === 'completed')
      if (hasIndexedDocs) {
        setConfirmModal({
          open: true,
          title: '切换嵌入模型',
          message: '当前知识库已有向量化的文档，切换嵌入模型后需要重新向量化才能使新模型生效。是否立即对所有文档进行重新向量化？',
          type: 'warning',
          secondaryLabel: '仅保存设置',
          onSecondary: () => doSaveSettings(false),
          onConfirm: () => doSaveSettings(true),
        })
      } else {
        doSaveSettings(false)
      }
    }
  }, [kb?.embedding_model])

  // 顶部栏上传（单文件）
  async function uploadFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]; if (!file) return
    performSingleUpload(file)
    e.target.value = ''
  }

  async function performSingleUpload(file: File) {
    setUploading(true)
    try {
      const fd = new FormData(); fd.append('file', file)
      await uploadKnowledgeDocument(kbId, fd)
      await loadDocs(true)
    } finally { setUploading(false) }
  }

  // 从工具栏上传文件（支持多文件）
  async function uploadFileFromToolbar(e: React.ChangeEvent<HTMLInputElement>) {
    const files = e.target.files; if (!files || files.length === 0) return
    performMultiUpload(Array.from(files))
    e.target.value = ''
  }

  async function performMultiUpload(files: File[]) {
    setUploading(true)
    try {
      for (const file of files) {
        const fd = new FormData(); fd.append('file', file)
        await uploadKnowledgeDocument(kbId, fd)
      }
      await loadDocs(true)
    } finally {
      setUploading(false)
    }
  }

  async function addManual() {
    if (!manualName.trim() || !manualContent.trim()) return
    await createManualKnowledgeDocument(kbId, { name: manualName, content: manualContent })
    setShowManual(false); setManualName(''); setManualContent(''); await loadDocs(true)
  }

  async function delDoc(id: string) {
    if (!confirm('确定删除该文档？')) return
    await deleteKnowledgeDocument(kbId, id)
    await loadDocs(true)
  }

  async function viewSegs(doc: Doc) {
    setSelDoc(doc); setSegsLoading(true)
    try { const r = await fetchKnowledgeSegments(doc.id); const d = await r.json(); setSegs(d.items || []) }
    catch { setSegs([]) } finally { setSegsLoading(false) }
  }

  function downloadFile(doc: Doc) {
    window.open(`/api/knowledge/${kbId}/documents/${doc.id}/download`, '_blank')
  }

  // 打开分块详情（编辑模式）
  function openSegDetail(seg: Seg) {
    setEditingSeg(seg)
    setEditContent(seg.content)
    setEditKeywords((seg.keywords || []).join(', '))
    setShowSegDetail(true)
  }

  // 关闭分块详情
  function closeSegDetail() {
    setShowSegDetail(false)
    setEditingSeg(null)
  }

  // 保存分块编辑
  async function saveSegEdit() {
    if (!editingSeg || !editContent.trim()) return
    setSavingSeg(true)
    try {
      const keywords = editKeywords.split(',').map(k => k.trim()).filter(Boolean)
      const res = await updateKnowledgeSegment(editingSeg.id, { content: editContent, keywords })
      if (res.ok) {
        // 更新本地状态
        setSegs(prev => prev.map(s => s.id === editingSeg.id ? { ...s, content: editContent, keywords } : s))
        closeSegDetail()
        // 刷新分段列表
        if (selDoc) viewSegs(selDoc)
      }
    } catch (err) {
      console.error('保存分段失败:', err)
    } finally {
      setSavingSeg(false)
    }
  }

  // 切换分块启用状态
  async function toggleSegEnabled(seg: Seg) {
    try {
      await updateKnowledgeSegment(seg.id, { enabled: !seg.enabled })
      setSegs(prev => prev.map(s => s.id === seg.id ? { ...s, enabled: !s.enabled } : s))
    } catch (err) {
      console.error('切换分段状态失败:', err)
    }
  }

  // 复制分块内容
  function copySegContent(content: string) {
    navigator.clipboard.writeText(content)
  }

  // 弹出保存确认（嵌入模型或分段配置变更时提示重新向量化）
  function showSaveConfirm() {
    const hasIndexedDocs = docs.some(d => d.status === 'completed')
    const embedModelChanged = kb?.embedding_model && kb.embedding_model !== initialState.embedding_model
    const processRuleChanged = JSON.stringify(processRule) !== JSON.stringify(initialState.process_rule ?? {})
    const needsRevectorize = embedModelChanged || processRuleChanged
    if (!hasIndexedDocs || !needsRevectorize) {
      // 没有已索引文档，或无需重新向量化 → 直接保存
      doSaveSettings(false)
      return
    }

    const reasons: string[] = []
    if (embedModelChanged) reasons.push('切换嵌入模型')
    if (processRuleChanged) reasons.push('修改分段配置')
    const title = reasons.join(' + ')
    const message = `当前知识库已有向量化的文档，${reasons.join('、')}后需要重新向量化才能使新设置生效。是否立即对所有文档进行重新向量化？`

    setConfirmModal({
      open: true,
      title,
      message,
      type: 'warning',
      secondaryLabel: '仅保存设置，不重新向量化',
      onSecondary: () => doSaveSettings(false),
      onConfirm: () => doSaveSettings(true),
    })
  }

  async function doSaveSettings(revectorize: boolean) {
    if (!kb) return
    // 任一分段规则改变都会影响之后的切片；不能只保存而继续沿用旧 segments。
    const processRuleChanged = JSON.stringify(processRule) !== JSON.stringify(initialState.process_rule ?? {})
    const shouldRevectorize = revectorize || processRuleChanged
    setSaving(true)
    try {
      // 1. 保存主设置
      const body: any = { 
        name: kbName, 
        description: kbDesc,
        embedding_model: kb.embedding_model,
        embedding_provider: kb.embedding_provider,
        indexing_technique: kb.indexing_technique,
        parser_id: parserId,
      }
      body.retrieval_config = {
        retrieval_method: retrievalMethod,
        top_k: retrievalTopK,
        score_threshold: retrievalScoreThresholdEnabled ? retrievalScoreThreshold : 0.0,
        score_threshold_enabled: retrievalScoreThresholdEnabled,
        vector_weight: retrievalVectorWeight,
        keyword_weight: retrievalKeywordWeight,
        reranking: {
          reranking_enabled: retrievalRerankEnabled,
          reranking_model_id: retrievalRerankModelId,
        },
      }
      if (process.env.NODE_ENV === 'development') {
        console.log('doSaveSettings: sending PATCH', body)
      }
      const res = await updateKnowledgeBase(kbId, body)
      if (!res.ok) {
        const errText = await res.text()
        console.error('Save failed:', res.status, errText)
        throw new Error(`保存失败: ${res.status} ${errText}`)
      }
      const savedKb = await res.json()
      if (process.env.NODE_ENV === 'development') {
        console.log('Save success:', savedKb)
      }
      setKb(savedKb)

      // 2. 同时保存分段配置（合并到主保存流程）
      try {
        const ruleResponse = await updateKnowledgeProcessRule(kbId, {
          mode: processRule.mode,
          rules: processRule.rules,
        })
        if (!ruleResponse.ok) throw new Error(await ruleResponse.text())
        setInitialState(prev => ({ ...prev, process_rule: processRule }))
      } catch (e) {
        throw new Error(`保存分段配置失败：${e instanceof Error ? e.message : String(e)}`)
      }

      // 重置未保存修改状态
      setHasUnsavedChanges(false)
      if (shouldRevectorize) {
        try {
          const reindexRes = await reindexKnowledgeBase(kbId, { mode: processRule.mode, rules: processRule.rules })
          if (!reindexRes.ok) console.error('Reindex failed:', reindexRes.status)
          setTimeout(() => loadDocs(true), 3000)
        } catch (e) { console.error('Reindex error:', e) }
      }
      setConfirmModal({ open: true, title: '保存成功', message: shouldRevectorize ? '设置已保存，重新切片与向量化任务已启动。' : '设置已保存成功。', type: 'success' })
    } catch (err) {
      console.error('doSaveSettings error:', err)
      setConfirmModal({ open: true, title: '保存失败', message: `设置保存失败: ${err instanceof Error ? err.message : '请重试'}`, type: 'error' })
    } finally { setSaving(false) }
  }

  // 加载 Embedding 模型列表（从模型配置）
  async function loadEmbeddingModels() {
    try {
      const r = await fetchEmbeddingModels()
      if (r.ok) {
        const d = await r.json()
        setEmbeddingModels(d.models || [])
      }
    } catch {}
  }

  // 加载 Rerank 模型列表，自动选择默认模型
  async function loadRerankModels() {
    try {
      const r = await fetchRerankModels()
      if (r.ok) {
        const d = await r.json()
        const models = d.models || []
        setRerankModels(models)
        // 自动选择默认模型
        if (models.length > 0 && !retrievalRerankModelId) {
          const defaultModel = models.find((m: any) => m.is_default) || models[0]
          setRetrievalRerankModelId(defaultModel.id)
        }
      }
    } catch {}
  }

  // 加载分段配置
  async function loadProcessRule() {
    try {
      const res = await fetchKnowledgeProcessRule(kbId)
      const data = await res.json()
      const rule = {
        mode: data.mode || 'custom',
        rules: data.rules || { chunk_token_num: 1500, chunk_overlap: 100, separator: '\n' },
      }
      setProcessRule(rule)
      // 同时记录到初始状态，用于未保存修改检测
      setInitialState(prev => ({ ...prev, process_rule: rule }))
    } catch (err) {
      console.error('加载分段配置失败:', err)
    }
  }

  async function reindexAll() {
    // 防止用户改了表单却直接点击“重新索引”，导致服务端仍按旧 process-rule 重建。
    if (hasUnsavedChanges) {
      showSaveConfirm()
      return
    }
    if (!confirm('确定要重新索引所有文档吗？这将删除旧的向量数据并重新生成。')) return
    setReindexing(true)
    setReindexResult(null)
    try {
      const res = await reindexKnowledgeBase(kbId, { mode: processRule.mode, rules: processRule.rules })
      const data = await res.json()
      setReindexResult({
        ok: true,
        reindexed: data.reindexed,
        total: data.total,
        message: data.message,
      })
      // 等待一段时间后刷新文档列表
      setTimeout(() => loadDocs(true), 5000)
    } catch {
      setReindexResult({ ok: false, errors: [{ doc_id: '', error: '网络错误' }] })
    } finally {
      setReindexing(false)
    }
  }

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