'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback, useRef } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import {
  ArrowLeft, Database, FileText, Upload, Plus, Trash2,
  CheckCircle2, XCircle, Clock, Search, Eye,
  Settings, Loader2, FileDown, Target, MoreHorizontal,
  RefreshCw, ChevronRight, Edit3, Save, X, Copy, BarChart3,
} from 'lucide-react'
import { formatDateTime } from '@/lib/datetime'
import { csrfHeaders } from '@/lib/api'
import './page.css'

interface KnowledgeBase {
  id: string; name: string; description: string;
  embedding_model: string; embedding_provider: string;
  indexing_technique: string; parser_id: string;
  enabled: boolean; retrieval_config: Record<string, any>;
}
interface Doc {
  id: string; name: string; source_type: string; status: string;
  word_count: number; token_count: number; hit_count: number;
  error_message: string; enabled: boolean; created_at: string; path: string;
}
interface Seg {
  id: string; content: string; content_type?: string; token_count: number; hit_count: number;
  enabled: boolean; position: number; created_at: string; keywords: string[];
  block_type?: string; parent_id?: string; start_position?: number;
}
interface ModelConfigItem {
  id: string; name: string; provider: string; model: string; is_default: boolean;
}

// 内容类型配置（对标 RAGFlow 10 种版面类型）
const CONTENT_TYPE_CONFIG: Record<string, { label: string; color: string; bg: string; border: string }> = {
  text: { label: 'Text', color: '#6366f1', bg: '#f0f0ff', border: '#c7d2fe' },
  table: { label: 'Table', color: '#16a34a', bg: '#f0fdf4', border: '#bbf7d0' },
  figure: { label: 'Figure', color: '#ea580c', bg: '#fff7ed', border: '#fed7aa' },
  figure_caption: { label: 'Figure Caption', color: '#c2410c', bg: '#fef3c7', border: '#fde68a' },
  title: { label: 'Title', color: '#7c3aed', bg: '#f5f3ff', border: '#ddd6fe' },
  table_caption: { label: 'Table Caption', color: '#0891b2', bg: '#ecfeff', border: '#a5f3fc' },
  header: { label: 'Header', color: '#6b7280', bg: '#f9fafb', border: '#e5e7eb' },
  footer: { label: 'Footer', color: '#6b7280', bg: '#f9fafb', border: '#e5e7eb' },
  reference: { label: 'Reference', color: '#475569', bg: '#f1f5f9', border: '#cbd5e1' },
  equation: { label: 'Equation', color: '#be185d', bg: '#fdf2f8', border: '#fbcfe8' },
}

const STRATEGY_HELP: Record<string, { title: string; description: string; effect: string }> = {
  recursive: { title: '递归分块', description: '按段落、换行、句子和词的优先级逐层切分，尽量保持语义完整。', effect: '适合大多数正文、说明书和混合结构文档。' },
  fixed_size: { title: '固定大小分块', description: '按固定字符数切分，并用重叠区域承接上下文。', effect: '块大小稳定，成本和召回数量容易预测。' },
  sentence: { title: '句子分块', description: '识别句子边界，避免从一句话中间截断。', effect: '适合问答、短句密集型内容。' },
  paragraph: { title: '段落分块', description: '以自然段落作为最小切分单元。', effect: '保留作者原有的内容组织结构。' },
  newline: { title: '换行符分割', description: '严格按换行切分，不额外合并文本。', effect: '适合日志、代码和逐行记录。' },
  semantic: { title: '语义分块', description: '在相邻句子主题明显变化的位置建立边界。', effect: '同一主题内容更集中，但计算成本更高。' },
  parent_child: { title: '父子分块', description: '小粒度子块负责精准命中，大粒度父块负责返回完整上下文。', effect: '检索命中子块后返回所属父块，兼顾精度与可读性。' },
  late_chunking: { title: '延迟分块', description: '先保留句子级语义，检索阶段再组合上下文。', effect: '降低预切分造成的语义损失。' },
  sliding_window: { title: '滑动窗口', description: '按固定窗口和较小步长移动，形成连续覆盖。', effect: '边界内容会出现在相邻块中，减少上下文断裂。' },
}

type Tab = 'documents' | 'hitTesting' | 'statistics' | 'settings'

export default function KnowledgeDetailPage() {
  const params = useParams()
  const searchParams = useSearchParams()
  const kbId = params.id as string
  const [kb, setKb] = useState<KnowledgeBase | null>(null)
  const [docs, setDocs] = useState<Doc[]>([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [tab, setTab] = useState<Tab>(searchParams.get('tab') === 'settings' ? 'settings' : 'documents')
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
  const [processRule, setProcessRule] = useState({
    mode: 'custom',
    rules: { chunk_token_num: 1500, chunk_overlap: 100, separator: '\n', strategy: 'recursive', similarity_threshold: .75, window_step: 400, parent_chunk_size: 2000, child_chunk_size: 400 },
  })

  // Reindex
  const [reindexing, setReindexing] = useState(false)
  const [reindexResult, setReindexResult] = useState<{ ok: boolean; reindexed?: number; total?: number; errors?: Array<{ doc_id: string; error: string }>; message?: string } | null>(null)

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
  const [confirmModal, setConfirmModal] = useState<{ open: boolean; title: string; message: string; type: 'success' | 'warning' | 'error'; onConfirm?: () => void; onSecondary?: () => void; secondaryLabel?: string }>({
    open: false, title: '', message: '', type: 'success',
  })



  const loadKb = useCallback(async () => {
    try { const r = await fetch(`/api/v1/knowledge-bases/${kbId}`); if (r.ok) { const d = await r.json(); setKb(d); setKbName(d.name); setKbDesc(d.description);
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
      const r = await fetch(`/api/v1/knowledge-bases/${kbId}/documents`, { cache: 'no-store' })
      const d = await r.json()
      setDocs(d.items || [])
      setDocTotal(d.total || 0)
    } catch {} finally {
      if (!silent) setLoading(false)
    }
  }, [kbId])

  useEffect(() => { loadKb(); loadDocs() }, [loadKb, loadDocs])

  useEffect(() => {
    const shouldPoll = docs.some(doc => doc.status === 'pending' || doc.status === 'processing')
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
      await fetch(`/api/v1/knowledge-bases/${kbId}/documents/upload`, {
        method: 'POST',
        headers: csrfHeaders(),
        body: fd,
      })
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
        await fetch(`/api/v1/knowledge-bases/${kbId}/documents/upload`, {
          method: 'POST',
          headers: csrfHeaders(),
          body: fd,
        })
      }
      await loadDocs(true)
    } finally {
      setUploading(false)
    }
  }

  async function addManual() {
    if (!manualName.trim() || !manualContent.trim()) return
    await fetch(`/api/v1/knowledge-bases/${kbId}/documents/manual`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: manualName, content: manualContent }),
    })
    setShowManual(false); setManualName(''); setManualContent(''); await loadDocs(true)
  }

  async function delDoc(id: string) {
    if (!confirm('确定删除该文档？')) return
    await fetch(`/api/v1/knowledge-bases/${kbId}/documents/${id}`, { method: 'DELETE' })
    await loadDocs(true)
  }

  async function viewSegs(doc: Doc) {
    setSelDoc(doc); setSegsLoading(true)
    try { const r = await fetch(`/api/v1/knowledge-bases/documents/${doc.id}/segments`); const d = await r.json(); setSegs(d.items || []) }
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
      const res = await fetch(`/api/v1/knowledge-bases/segments/${editingSeg.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: editContent, keywords }),
      })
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
      await fetch(`/api/v1/knowledge-bases/segments/${seg.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: !seg.enabled }),
      })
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
      const res = await fetch(`/api/v1/knowledge-bases/${kbId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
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
        const ruleResponse = await fetch(`/api/v1/knowledge-bases/${kbId}/process-rule`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            mode: processRule.mode,
            rules: processRule.rules,
          }),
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
          const reindexRes = await fetch(`/api/v1/knowledge-bases/${kbId}/reindex-all`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mode: processRule.mode, rules: processRule.rules }),
          })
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
      const r = await fetch('/api/v1/model/embedding-models')
      if (r.ok) {
        const d = await r.json()
        setEmbeddingModels(d.models || [])
      }
    } catch {}
  }

  // 加载 Rerank 模型列表，自动选择默认模型
  async function loadRerankModels() {
    try {
      const r = await fetch('/api/v1/model/rerank-models')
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
      const res = await fetch(`/api/v1/knowledge-bases/${kbId}/process-rule`)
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
      const res = await fetch(`/api/v1/knowledge-bases/${kbId}/reindex-all`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: processRule.mode, rules: processRule.rules }),
      })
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
      {/* Top Header */}
      <div className="kdTopBar">
        <div className="kdTopBarLeft">
          <Link href="/knowledge" className="kdTopBarBack"><ArrowLeft size={16} /></Link>
          <div className="kdTopBarIcon"><Database size={16} /></div>
          <div>
            <div className="kdTopBarTitle">{kb.name}</div>
            <div className="kdTopBarDesc">{kb.description || '知识库描述'}</div>
          </div>
        </div>
      </div>

      <div className="kdMainLayout">
        {/* Left Sidebar */}
        <div className="kdSidebar">
          <button className={`kdSidebarItem ${tab === 'documents' ? 'active' : ''}`} onClick={() => { setTab('documents'); setSelDoc(null) }}>
            <FileText size={16} /> 文档
          </button>
          <Link href={`/knowledge/${kbId}/hit-testing`} className={`kdSidebarItem ${tab === 'hitTesting' ? 'active' : ''}`}>
            <Target size={16} /> 召回测试
          </Link>
          <Link href={`/knowledge/${kbId}/statistics`} className={`kdSidebarItem ${tab === 'statistics' ? 'active' : ''}`}>
            <BarChart3 size={16} /> 查询统计
          </Link>
          <button className={`kdSidebarItem ${tab === 'settings' ? 'active' : ''}`} onClick={() => setTab('settings')}>
            <Settings size={16} /> 设置
          </button>
        </div>

        {/* Main Content */}
        <div className="kdContentArea">
          {tab === 'documents' && (
            <div className="kdDocPage">
              <div className="kdDocToolbar">
                <div className="kdDocSearch">
                  <Search size={14} />
                  <input
                    placeholder="搜索文档名称..."
                    value={docSearch}
                    onChange={e => setDocSearch(e.target.value)}
                  />
                </div>
                <div className="kdDocActions">
                  <label className="kdBtn kdBtnOutline" style={{ cursor: 'pointer' }}>
                    <Plus size={14} /> 添加文件
                    <input
                      type="file"
                      accept=".txt,.md,.pdf,.docx,.xlsx,.html,.csv"
                      onChange={uploadFileFromToolbar}
                      style={{ display: 'none' }}
                      multiple
                    />
                  </label>
                  <button className="kdBtn kdBtnOutline" onClick={() => setShowManual(true)}>
                    <Plus size={14} /> 添加文本
                  </button>
                </div>
              </div>

              <div className="kdDocTable">
                <div className="kdDocTableHeader">
                  <div className="kdDocCol" style={{ width: 40 }}></div>
                  <div className="kdDocCol" style={{ flex: 1 }}>名称</div>
                  <div className="kdDocCol" style={{ width: 80 }}>分段模式</div>
                  <div className="kdDocCol" style={{ width: 80 }}>字符数</div>
                  <div className="kdDocCol" style={{ width: 80 }}>命中次数</div>
                  <div className="kdDocCol" style={{ width: 160 }}>上传时间</div>
                  <div className="kdDocCol" style={{ width: 80 }}>状态</div>
                  <div className="kdDocCol" style={{ width: 100 }}>操作</div>
                </div>

                {loading ? (
                  <div className="kdLoader" style={{ minHeight: 200 }}><div className="kbSpinner" /></div>
                ) : filteredDocs.length === 0 ? (
                  <div className="kdEmpty">
                    <FileText size={48} style={{ color: '#d1d5db' }} />
                    <p style={{ color: '#9ca3af', marginTop: 12 }}>
                      {docSearch ? '未找到匹配的文档' : '暂无文档'}
                    </p>
                    <p style={{ color: '#d1d5db', fontSize: 12, marginTop: 4 }}>
                      {docSearch ? '尝试其他搜索词' : '点击顶部「添加文件」或工具栏「添加文本」开始'}
                    </p>
                  </div>
                ) : (
                  filteredDocs.map(doc => (
                    <div key={doc.id} className="kdDocTableRow">
                      <div className="kdDocCol" style={{ width: 40 }}>
                        <input type="checkbox" className="kdCheckbox" />
                      </div>
                      <div className="kdDocCol" style={{ flex: 1 }}>
                        <Link href={`/knowledge/${kbId}/documents/${doc.id}`} className="kdDocFileName">
                          <FileText size={14} style={{ color: '#6366f1', flexShrink: 0 }} />
                          <span className="kdDocName">{doc.name}</span>
                        </Link>
                      </div>
                      <div className="kdDocCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>
                        {kb.retrieval_config?.processing_rule?.mode === 'custom' ? '自定义' : '通用'}
                      </div>
                      <div className="kdDocCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>{doc.word_count}</div>
                      <div className="kdDocCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>{doc.hit_count || 0}</div>
                      <div className="kdDocCol" style={{ width: 160, fontSize: 12, color: '#6b7280' }}>{formatDateTime(doc.created_at)}</div>
                      <div className="kdDocCol" style={{ width: 80 }}>{badge(doc.status)}</div>
                      <div className="kdDocCol" style={{ width: 100 }}>
                        <div className="kdDocRowActions">
                          <button className="kdRowAction" onClick={() => viewSegs(doc)} title="查看片段"><Eye size={14} /></button>
                          {doc.source_type === 'upload' && doc.path && (
                            <button className="kdRowAction" onClick={() => downloadFile(doc)} title="预览/下载"><FileDown size={14} /></button>
                          )}
                          <button className="kdRowAction" onClick={() => delDoc(doc.id)} title="删除"><Trash2 size={14} /></button>
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </div>

              {docTotal > 20 && (
                <div className="kdPagination">
                  <button className="kdBtn kdBtnOutline" disabled={docPage <= 1} onClick={() => { setDocPage(p => p - 1); loadDocs(true) }}>上一页</button>
                  <span>{docPage} / {Math.ceil(docTotal / 20)}</span>
                  <button className="kdBtn kdBtnOutline" disabled={docPage * 20 >= docTotal} onClick={() => { setDocPage(p => p + 1); loadDocs(true) }}>下一页</button>
                </div>
              )}
            </div>
          )}

          {tab === 'settings' && (
            <div className="kdSettingsPageWrapper">
              <div className="kdSettingsPage">
                <h3 className="kdSettingsTitle">知识库设置</h3>

                {/* 基本信息 */}
                <div className="kdDivider" />
                <div className="kdSettingsRow">
                  <div className="kdSettingsLabel">基本信息</div>
                  <div className="kdSettingsContent">
                    <div className="kdSettingsField">
                      <label className="kdSettingsFieldLabel">名称</label>
                      <input className="kdSettingsInput" value={kbName} onChange={e => setKbName(e.target.value)} />
                    </div>
                    <div className="kdSettingsField">
                      <label className="kdSettingsFieldLabel">描述</label>
                      <textarea className="kdSettingsTextarea" value={kbDesc} onChange={e => setKbDesc(e.target.value)} rows={3} />
                    </div>
                  </div>
                </div>

                {/* 索引方式 & 嵌入模型 */}
                <div className="kdDivider" />
                <div className="kdSettingsRow">
                  <div className="kdSettingsLabel">索引方式</div>
                  <div className="kdSettingsContent">
                    <div className="kdMethodCards">
                      <button
                        className={`kdMethodCard ${kb.indexing_technique === 'high_quality' ? 'active' : ''}`}
                        onClick={() => setKb({ ...kb, indexing_technique: 'high_quality' })}
                      >
                        <span className="kdMethodCardTitle">高质量</span>
                        <span className="kdMethodCardDesc">使用嵌入模型进行语义检索</span>
                      </button>
                      <button
                        className={`kdMethodCard ${kb.indexing_technique === 'economy' ? 'active' : ''}`}
                        onClick={() => setKb({ ...kb, indexing_technique: 'economy' })}
                      >
                        <span className="kdMethodCardTitle">经济</span>
                        <span className="kdMethodCardDesc">使用关键词索引，节省成本</span>
                      </button>
                    </div>
                  </div>
                </div>

                <div className="kdSettingsRow">
                  <div className="kdSettingsLabel">嵌入模型</div>
                  <div className="kdSettingsContent">
                    {embeddingModels.length === 0 ? (
                      <div className="kdEmptyModelNotice">
                        <p>暂未配置嵌入模型</p>
                        <a href="/settings/models" className="kdLink">去设置模型 →</a>
                      </div>
                    ) : (
                      <select
                        className="kdSettingsSelect"
                        value={kb.embedding_model || ''}
                        onChange={(e) => {
                          const newModel = e.target.value
                          const found = embeddingModels.find(m => m.model === newModel)
                          setKb(prev => prev ? { ...prev, embedding_model: newModel, embedding_provider: found?.provider || '' } : prev)
                        }}
                      >
                      {embeddingModels.map(m => (
                        <option key={m.id} value={m.model}>
                          {m.name} {m.is_default ? '(默认)' : ''}
                        </option>
                      ))}
                      </select>
                    )}
                  </div>
                </div>

              {/* PDF 解析器 */}
              <div className="kdDivider" />
              <div className="kdSettingsRow">
                <div className="kdSettingsLabel">PDF 解析器</div>
                <div className="kdSettingsContent">
                  <p className="kdSettingsDesc">选择用于解析 PDF 文档的引擎。注意：切到 MinerU 在线解析后，新上传的 PDF 文档将使用新引擎处理。</p>
                  <div className="kdMethodCards">
                    <button
                      className={`kdMethodCard ${parserId === 'paddle_ocr' ? 'active' : ''}`}
                      onClick={() => setParserId('paddle_ocr')}
                    >
                      <span className="kdMethodCardTitle">📄 本地 PaddleOCR</span>
                      <span className="kdMethodCardDesc">本地 OCR 引擎，无需联网，处理较快</span>
                    </button>
                    <button
                      className={`kdMethodCard ${parserId === 'mineru' ? 'active' : ''}`}
                      onClick={() => setParserId('mineru')}
                    >
                      <span className="kdMethodCardTitle">☁️ MinerU 在线解析</span>
                      <span className="kdMethodCardDesc">在线 API，高精度版面分析，适合复杂排版文档</span>
                    </button>
                  </div>
                </div>
              </div>

              {/* 分段设置 */}
              <div className="kdDivider" />
              <div className="kdSettingsRow">
                <div className="kdSettingsLabel">分段设置</div>
                <div className="kdSettingsContent">
                  <p className="kdSettingsDesc">配置文档切分规则，保存后会立即用于新上传文档；当前知识库已有文档时，保存操作会确认是否重新切片并重新向量化。</p>
                  <div className="kdSettingsGrid kdChunkingGrid">
                    <div className="kdSettingsField">
                      <label className="kdSettingsFieldLabel">分段模式</label>
                      <select
                        className="kdSettingsSelect"
                        value={processRule.mode}
                        onChange={(e) => setProcessRule(p => ({ ...p, mode: e.target.value }))}
                      >
                        <option value="automatic">自动</option>
                        <option value="custom">自定义</option>
                      </select>
                    </div>
                    <div className="kdSettingsField">
                      <label className="kdSettingsFieldLabel">分块策略</label>
                      <select className="kdSettingsSelect" value={selectedStrategy} onChange={(e) => setProcessRule(p => ({ ...p, rules: { ...p.rules, strategy: e.target.value } }))}>
                        <option value="recursive">递归分块（推荐）</option><option value="fixed_size">固定大小分块</option><option value="sentence">基于句子分块</option><option value="paragraph">基于段落分块</option><option value="newline">换行符分割</option><option value="semantic">语义分块</option><option value="parent_child">父子分块</option><option value="late_chunking">延迟分块</option><option value="sliding_window">滑动窗口</option>
                      </select>
                    </div>
                    {selectedStrategy === 'semantic' && <div className="kdSettingsField"><label className="kdSettingsFieldLabel">语义相似度阈值</label><input className="kdSettingsInput" type="number" min="0.1" max="0.95" step="0.05" value={processRule.rules.similarity_threshold || .75} onChange={e => setProcessRule(p => ({ ...p, rules: { ...p.rules, similarity_threshold: Number(e.target.value) } }))} /></div>}
                    {(selectedStrategy === 'sliding_window' || selectedStrategy === 'late_chunking') && <div className="kdSettingsField"><label className="kdSettingsFieldLabel">窗口步长</label><input className="kdSettingsInput" type="number" value={processRule.rules.window_step || 400} onChange={e => setProcessRule(p => ({ ...p, rules: { ...p.rules, window_step: Number(e.target.value) } }))} /></div>}
                    {selectedStrategy === 'parent_child' && <><div className="kdSettingsField"><label className="kdSettingsFieldLabel">父块大小（上下文）</label><input className="kdSettingsInput" type="number" value={processRule.rules.parent_chunk_size || 2000} onChange={e => setProcessRule(p => ({ ...p, rules: { ...p.rules, parent_chunk_size: Number(e.target.value) } }))} /></div><div className="kdSettingsField"><label className="kdSettingsFieldLabel">子块大小（检索命中点）</label><input className="kdSettingsInput" type="number" value={processRule.rules.child_chunk_size || 400} onChange={e => setProcessRule(p => ({ ...p, rules: { ...p.rules, child_chunk_size: Number(e.target.value) } }))} /></div></>}
                    {showRuleSeparator && <div className="kdSettingsField">
                      <label className="kdSettingsFieldLabel">分段标识符</label>
                      <input
                        className="kdSettingsInput"
                        value={processRule.rules.separator || '\n'}
                        onChange={(e) => setProcessRule(p => ({
                          ...p,
                          rules: { ...p.rules, separator: e.target.value },
                        }))}
                        placeholder="如 \n\n 表示空行分段"
                      />
                    </div>}
                    {showRuleChunkSize && <div className="kdSettingsField">
                      <label className="kdSettingsFieldLabel">分段最大长度（字符）</label>
                      <input
                        className="kdSettingsInput"
                        type="number"
                        min={100}
                        max={10000}
                        step={100}
                        value={processRule.rules.chunk_token_num || 1500}
                        onChange={(e) => setProcessRule(p => ({
                          ...p,
                          rules: { ...p.rules, chunk_token_num: parseInt(e.target.value) || 1500 },
                        }))}
                      />
                    </div>}
                    {showRuleOverlap && <div className="kdSettingsField">
                      <label className="kdSettingsFieldLabel">分段重叠长度（字符）</label>
                      <input
                        className="kdSettingsInput"
                        type="number"
                        min={0}
                        max={1000}
                        step={10}
                        value={processRule.rules.chunk_overlap || 100}
                        onChange={(e) => setProcessRule(p => ({
                          ...p,
                          rules: { ...p.rules, chunk_overlap: parseInt(e.target.value) || 100 },
                        }))}
                      />
                    </div>}
                  </div>
                  <div className="kdStrategyHelp">
                    <div className="kdStrategyHelpBadge">效果说明</div>
                    <strong>{STRATEGY_HELP[selectedStrategy]?.title}</strong>
                    <p>{STRATEGY_HELP[selectedStrategy]?.description}</p>
                    <div className="kdStrategyEffect">{STRATEGY_HELP[selectedStrategy]?.effect}</div>
                    {selectedStrategy === 'parent_child' && <div className="kdParentChildDemo"><span>父块（完整上下文）</span><div>↳ 子块 A（检索命中点）</div><div>↳ 子块 B（检索命中点）</div></div>}
                  </div>
                </div>
              </div>

              {/* 检索设置 */}
              <div className="kdDivider" />
              <div className="kdSettingsRow">
                <div className="kdSettingsLabel">检索设置</div>
                <div className="kdSettingsContent">
                  <p className="kdSettingsDesc">配置默认的检索参数，可在召回测试页面临时修改。</p>

                  <div className="kdSettingsField">
                    <label className="kdSettingsFieldLabel">检索方法</label>
                    <div className="kdMethodCards">
                      <button
                        className={`kdMethodCard ${retrievalMethod === 'semantic_search' ? 'active' : ''}`}
                        onClick={() => setRetrievalMethod('semantic_search')}
                      >
                        <span className="kdMethodCardTitle">语义检索</span>
                        <span className="kdMethodCardDesc">基于向量相似度</span>
                      </button>
                      <button
                        className={`kdMethodCard ${retrievalMethod === 'full_text_search' ? 'active' : ''}`}
                        onClick={() => setRetrievalMethod('full_text_search')}
                      >
                        <span className="kdMethodCardTitle">全文检索</span>
                        <span className="kdMethodCardDesc">基于关键词匹配</span>
                      </button>
                      <button
                        className={`kdMethodCard ${retrievalMethod === 'hybrid_search' ? 'active' : ''}`}
                        onClick={() => setRetrievalMethod('hybrid_search')}
                      >
                        <span className="kdMethodCardTitle">混合检索</span>
                        <span className="kdMethodCardDesc">语义 + 关键词，推荐</span>
                      </button>
                    </div>
                  </div>

                  <div className="kdSettingsGrid">
                    <div className="kdSettingsField">
                      <label className="kdSettingsFieldLabel">Top K</label>
                      <div className="kdSliderRow">
                        <input
                          type="range"
                          className="kdSlider"
                          min={1} max={20} step={1}
                          value={retrievalTopK}
                          onChange={e => setRetrievalTopK(Number(e.target.value))}
                        />
                        <span className="kdSliderValue">{retrievalTopK}</span>
                      </div>
                    </div>
                    <div className="kdSettingsField">
                      <label className="kdSettingsFieldLabel">向量相似度权重</label>
                      <div className="kdSliderRow">
                        <input
                          type="range"
                          className="kdSlider"
                          min={0.01} max={1} step={0.01}
                          value={retrievalVectorWeight}
                          onChange={e => {
                            const v = Number(e.target.value)
                            setRetrievalVectorWeight(v)
                            setRetrievalKeywordWeight(+(1 - v).toFixed(2))
                          }}
                        />
                        <span className="kdSliderValue">{retrievalVectorWeight.toFixed(2)}</span>
                      </div>
                      <div className="kdWeightHint">
                        <span>vector {retrievalVectorWeight.toFixed(2)}</span>
                        <span>full-text {retrievalKeywordWeight.toFixed(2)}</span>
                      </div>
                    </div>
                  </div>

                  <div className="kdSettingsGrid" style={{ marginTop: 20 }}>
                    <div className="kdSettingsField">
                      <div className="kdSettingsRowInner">
                        <label className="kdSettingsFieldLabel" style={{ margin: 0 }}>分数阈值</label>
                        <label className="kdToggleSwitch">
                          <input
                            type="checkbox"
                            checked={retrievalScoreThresholdEnabled}
                            onChange={e => setRetrievalScoreThresholdEnabled(e.target.checked)}
                          />
                          <span className="kdToggleSlider"></span>
                        </label>
                      </div>
                      {retrievalScoreThresholdEnabled && (
                        <div className="kdSliderRow">
                          <input
                            type="range"
                            className="kdSlider"
                            min={0} max={1} step={0.01}
                            value={retrievalScoreThreshold}
                            onChange={e => setRetrievalScoreThreshold(Number(e.target.value))}
                          />
                          <span className="kdSliderValue">{retrievalScoreThreshold.toFixed(2)}</span>
                        </div>
                      )}
                    </div>
                    <div className="kdSettingsField">
                      <div className="kdSettingsRowInner">
                        <label className="kdSettingsFieldLabel" style={{ margin: 0 }}>Rerank 模型</label>
                        <label className="kdToggleSwitch">
                          <input
                            type="checkbox"
                            checked={retrievalRerankEnabled}
                            onChange={e => setRetrievalRerankEnabled(e.target.checked)}
                          />
                          <span className="kdToggleSlider"></span>
                        </label>
                      </div>
                      {retrievalRerankEnabled && (
                        <select
                          className="kdSettingsSelect"
                          value={retrievalRerankModelId}
                          onChange={e => setRetrievalRerankModelId(e.target.value)}
                        >
                          {rerankModels.length === 0 ? (
                            <option value="">暂无可用模型</option>
                          ) : (
                            rerankModels.map(m => (
                              <option key={m.id} value={m.id}>
                                {m.name} {m.is_default ? '(默认)' : ''}
                              </option>
                            ))
                          )}
                        </select>
                      )}
                    </div>
                  </div>
                </div>
              </div>

              {/* 索引维护 */}
              <div className="kdDivider" />
              <div className="kdSettingsRow">
                <div className="kdSettingsLabel">索引维护</div>
                <div className="kdSettingsContent">
                  <p className="kdSettingsDesc">如果召回测试中显示的文件名不正确，可以重新索引文档以更新向量元数据。</p>
                  <button className="kdBtn kdBtnOutline" onClick={reindexAll} disabled={reindexing}>
                    {reindexing ? '重新索引中...' : '重新索引所有文档'}
                  </button>
                  {reindexResult && (
                    <div style={{
                      marginTop: 12,
                      padding: 12,
                      background: reindexResult.ok ? '#dcfce7' : '#fee2e2',
                      borderRadius: 8,
                      fontSize: 13,
                    }}>
                      {reindexResult.ok ? (
                        <div style={{ color: '#16a34a' }}>
                          {reindexResult.message || `重新索引任务已启动，共 ${reindexResult.total} 个文档。请稍后刷新查看结果。`}
                        </div>
                      ) : (
                        <div>
                          <div style={{ color: '#dc2626', marginBottom: 8 }}>
                            重新索引失败：{reindexResult.reindexed || 0} / {reindexResult.total} 个文档成功
                          </div>
                          {reindexResult.errors && reindexResult.errors.length > 0 && (
                            <div style={{ color: '#6b7280', fontSize: 12 }}>
                              {reindexResult.errors.map((e, i) => (
                                <div key={i} style={{ marginBottom: 4 }}>
                                  <span style={{ color: '#9ca3af' }}>{e.doc_id ? `${e.doc_id.slice(0, 8)}...` : ''}</span>
                                  {e.error}
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>

              {/* 粘性保存栏 (Dify 风格) */}
              <div className="kdSaveBar">
                {hasUnsavedChanges && (
                  <span className="kdSaveBarUnsaved">
                    <span className="kdSaveBarDots" />
                    未保存的修改
                  </span>
                )}
                <button
                  className="kdBtn kdBtnPrimary"
                  onClick={showSaveConfirm}
                  disabled={saving || !hasUnsavedChanges}
                >
                  {saving ? '保存中...' : '保存设置'}
                </button>
                {hasUnsavedChanges && (
                  <button
                    className="kdBtn kdBtnOutline"
                    onClick={() => {
                      loadKb()
                      loadProcessRule()
                    }}
                    disabled={saving}
                  >
                    撤销修改
                  </button>
                )}
              </div>
            </div>
            </div>
          )}
        </div>

        {/* Right Panel - Segments */}
          {selDoc && (
            <div className="kdRightPanel">
              <div className="kdRightPanelHeader">
                <span className="kdRightPanelTitle">
                  <Eye size={14} style={{ marginRight: 6 }} />
                  {selDoc.name}
                </span>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                  <span style={{ fontSize: 11, color: '#9ca3af' }}>{segs.length} 个分段</span>
                  <button className="kdRightPanelClose" onClick={() => setSelDoc(null)}><XCircle size={16} /></button>
                </div>
              </div>
              <div className="kdRightPanelContent">
                {segsLoading ? <div className="kdLoader" style={{ minHeight: 200 }}><div className="kbSpinner" /></div>
                  : segs.length === 0 ? <div className="kdEmpty" style={{ padding: 24 }}><p>暂无片段</p></div>
                  : segs.map(s => {
                    const ct = s.content_type || 'text'
                    const typeConf = CONTENT_TYPE_CONFIG[ct] || CONTENT_TYPE_CONFIG.text
                    return (
                    <div key={s.id} className={`kdSegCard ${!s.enabled ? 'kdSegCardDisabled' : ''}`}>
                      <div className="kdSegCardHeader">
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <span className="kdSegCardPos">段落 #{s.position + 1}</span>
                          <span className="kdSegCardTokens">{s.token_count} tokens</span>
                          {/* 内容类型标签 */}
                          <span className="kdSegTypeBadge" style={{
                            color: typeConf.color,
                            background: typeConf.bg,
                            border: `1px solid ${typeConf.border}`,
                          }}>
                            {typeConf.label}
                          </span>
                          {!s.enabled && <span className="kdSegDisabledBadge">已禁用</span>}
                        </div>
                        <div style={{ display: 'flex', gap: 4 }}>
                          <button className="kdSegAction" onClick={() => openSegDetail(s)} title="编辑">
                            <Edit3 size={12} />
                          </button>
                          <button className="kdSegAction" onClick={() => toggleSegEnabled(s)} title={s.enabled ? '禁用' : '启用'}>
                            {s.enabled ? <X size={12} /> : <CheckCircle2 size={12} />}
                          </button>
                          <button className="kdSegAction" onClick={() => copySegContent(s.content)} title="复制">
                            <Copy size={12} />
                          </button>
                        </div>
                      </div>
                      {/* 不同内容类型渲染方式 */}
                      {ct === 'table' ? (
                        <div
                          className="kdSegCardContent kdSegCardContentTable"
                          dangerouslySetInnerHTML={{ __html: s.content }}
                        />
                      ) : ct === 'figure' ? (
                        <div
                          className="kdSegCardContent kdSegContentFigure"
                          dangerouslySetInnerHTML={{ __html: s.content }}
                        />
                      ) : ct === 'equation' ? (
                        <div className="kdSegCardContent kdSegContentEquation">{s.content}</div>
                      ) : (
                        <div className="kdSegCardContent">{s.content}</div>
                      )}
                      {s.keywords && s.keywords.length > 0 && (
                        <div className="kdSegKeywords">
                          {s.keywords.map((k, i) => (
                            <span key={i} className="kdSegKeyword">{k}</span>
                          ))}
                        </div>
                      )}
                    </div>
                    )
                  })
                }
              </div>
            </div>
          )}
      </div>

      {showManual && (
        <div className="kdModal" onClick={() => setShowManual(false)}>
          <div className="kdModalBox" onClick={e => e.stopPropagation()}>
            <h2 className="kdModalTitle">添加文本</h2>
            <div className="kdField"><label>文档名称 *</label><input value={manualName} onChange={e => setManualName(e.target.value)} placeholder="例如：FAQ文档" /></div>
            <div className="kdField"><label>文档内容 *</label><textarea value={manualContent} onChange={e => setManualContent(e.target.value)} placeholder="粘贴或输入文档内容..." rows={10} style={{ resize: 'none', fontFamily: 'monospace', fontSize: 13 }} /></div>
            <div className="kdModalBtns">
              <button className="kdBtn kdBtnOutline" onClick={() => { setShowManual(false); setManualName(''); setManualContent('') }}>取消</button>
              <button className="kdBtn kdBtnPrimary" onClick={addManual} disabled={!manualName.trim() || !manualContent.trim()}>添加</button>
            </div>
          </div>
        </div>
      )}

      {/* 分段编辑模态框 */}
      {showSegDetail && editingSeg && (
        <div className="kdModal kdModalLarge" onClick={closeSegDetail}>
          <div className="kdModalBox kdModalSegEdit" onClick={e => e.stopPropagation()}>
            <div className="kdModalSegHeader">
              <div>
                <h2 className="kdModalTitle" style={{ margin: 0 }}>编辑分段 #{editingSeg.position + 1}</h2>
                <p style={{ fontSize: 12, color: '#6b7280', margin: '4px 0 0' }}>
                  {editingSeg.token_count} tokens · {selDoc?.name}
                </p>
              </div>
              <button className="kdRightPanelClose" onClick={closeSegDetail}><XCircle size={20} /></button>
            </div>

            <div className="kdModalSegBody">
              <div className="kdField">
                <label>分段内容</label>
                <textarea
                  value={editContent}
                  onChange={e => setEditContent(e.target.value)}
                  rows={12}
                  style={{ resize: 'vertical', fontFamily: 'monospace', fontSize: 13, lineHeight: 1.6 }}
                />
              </div>

              <div className="kdField">
                <label>关键词（逗号分隔）</label>
                <input
                  value={editKeywords}
                  onChange={e => setEditKeywords(e.target.value)}
                  placeholder="例如：考试, 职业教育, 联合考试"
                />
              </div>
            </div>

            <div className="kdModalBtns">
              <button className="kdBtn kdBtnOutline" onClick={closeSegDetail}>取消</button>
              <button className="kdBtn kdBtnPrimary" onClick={saveSegEdit} disabled={savingSeg || !editContent.trim()}>
                {savingSeg ? <><Loader2 size={14} className="kdSpin" /> 保存中...</> : <><Save size={14} /> 保存</>}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 确认弹窗 */}
      {confirmModal.open && (
        <div className="kdModal" onClick={() => setConfirmModal(p => ({ ...p, open: false }))}>
          <div className="kdModalBox" style={{ maxWidth: 420 }} onClick={e => e.stopPropagation()}>
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12, marginBottom: 16 }}>
              <div style={{
                width: 36, height: 36, borderRadius: '50%', flexShrink: 0,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: confirmModal.type === 'success' ? '#dcfce7' : confirmModal.type === 'error' ? '#fee2e2' : '#fef3c7',
              }}>
                {confirmModal.type === 'success' ? <CheckCircle2 size={20} style={{ color: '#16a34a' }} /> :
                 confirmModal.type === 'error' ? <XCircle size={20} style={{ color: '#dc2626' }} /> :
                 <span style={{ fontSize: 18 }}>⚠</span>}
              </div>
              <div style={{ flex: 1 }}>
                <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600, color: '#171717' }}>{confirmModal.title}</h3>
                <p style={{ margin: '8px 0 0', fontSize: 13, color: '#6b7280', lineHeight: 1.6 }}>{confirmModal.message}</p>
              </div>
            </div>
            <div className="kdModalBtns" style={{ marginTop: 20 }}>
              {confirmModal.type === 'warning' && confirmModal.onSecondary && (
                <button className="kdBtn kdBtnOutline" onClick={() => {
                  setConfirmModal(p => ({ ...p, open: false }))
                  if (confirmModal.onSecondary) confirmModal.onSecondary()
                }}>
                  {confirmModal.secondaryLabel || '取消'}
                </button>
              )}
              <button
                className="kdBtn kdBtnPrimary"
                onClick={() => {
                  setConfirmModal(p => ({ ...p, open: false }))
                  if (confirmModal.onConfirm) confirmModal.onConfirm()
                }}
              >
                {confirmModal.type === 'warning' ? '确认并重新向量化' : '确定'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
