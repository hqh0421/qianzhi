'use client'

import { useState, useRef, useEffect } from 'react'
import { csrfHeaders } from '@/lib/api'
import {
  FileText,
  Upload,
  Trash2,
  ArrowRight,
  ArrowLeft,
  Check,
  Loader2,
  File,
  AlertCircle,
} from 'lucide-react'

interface ModelConfigItem {
  id: string; name: string; provider: string; model: string; is_default: boolean;
}

interface CreateWizardProps {
  onCreated: () => void
  onCancel: () => void
}

type Step = 'source' | 'process' | 'complete'
const CHUNK_STRATEGIES = [
  ['recursive', '递归分块', '推荐：按段落、换行、句子逐级保证语义完整'],
  ['fixed_size', '固定大小', '按字符/Token 固定长度切分'],
  ['sentence', '基于句子', '保持完整句子边界'],
  ['paragraph', '基于段落', '按自然段切分'],
  ['newline', '换行符分割', '适合日志、代码等规整文本'],
  ['semantic', '语义分块', '主题变化处自动切分'],
  ['parent_child', '父子分块', '子块命中，父块提供上下文'],
  ['late_chunking', '延迟分块', '保留句级语义，检索时组合'],
  ['sliding_window', '滑动窗口', '通过步长实现上下文覆盖'],
] as const

export default function CreateWizard({ onCreated, onCancel }: CreateWizardProps) {
  const [step, setStep] = useState<Step>('source')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [resourceScope, setResourceScope] = useState<'team' | 'personal'>('personal')
  const [files, setFiles] = useState<File[]>([])
  const [manualContent, setManualContent] = useState('')
  const [manualName, setManualName] = useState('')
  const [dataSource, setDataSource] = useState<'upload' | 'manual'>('upload')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const [createdKbId, setCreatedKbId] = useState('')
  const fileInputRef = useRef<HTMLInputElement>(null)

  // Step 2: 分段配置
  const [separator, setSeparator] = useState('\\n\\n')
  const [maxTokens, setMaxTokens] = useState(500)
  const [chunkOverlap, setChunkOverlap] = useState(50)
  const [tokenUnit, setTokenUnit] = useState<'characters' | 'tokens'>('characters')
  const [removeExtraSpaces, setRemoveExtraSpaces] = useState(true)
  const [removeUrlsEmails, setRemoveUrlsEmails] = useState(false)
  const [indexingTechnique, setIndexingTechnique] = useState<'high_quality' | 'economy'>('high_quality')
  const [topK, setTopK] = useState(5)
  // PDF 解析器选择
  const [parserId, setParserId] = useState<'paddle_ocr' | 'mineru'>('paddle_ocr')

  // 分段模式：normal（通用）| parent_child（父子分段）
  const [chunkStrategy, setChunkStrategy] = useState<string>('recursive')
  const [similarityThreshold, setSimilarityThreshold] = useState(0.75)
  const [windowStep, setWindowStep] = useState(400)
  const [parentChunkSize, setParentChunkSize] = useState(2000)
  const [childChunkSize, setChildChunkSize] = useState(400)

  // Rerank 模型配置
  const [rerankModels, setRerankModels] = useState<ModelConfigItem[]>([])
  const [embeddingModels, setEmbeddingModels] = useState<ModelConfigItem[]>([])
  const [embeddingModelId, setEmbeddingModelId] = useState('')
  const [rerankEnabled, setRerankEnabled] = useState(false)
  const [rerankModelId, setRerankModelId] = useState('')

  // 加载 Rerank 模型列表
  useEffect(() => {
    fetch('/api/v1/model/rerank-models')
      .then(r => r.json())
      .then(data => {
        const models: ModelConfigItem[] = data.models || []
        setRerankModels(models)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    fetch('/api/v1/model/embedding-models').then(r => r.json()).then(data => {
      const models: ModelConfigItem[] = data.models || []
      setEmbeddingModels(models)
      if (models.length === 0) {
        window.location.href = '/settings/models'
        return
      }
      setEmbeddingModelId((models.find(model => model.is_default) || models[0]).id)
    }).catch(() => {})
  }, [])

  function handleFileDrop(e: React.DragEvent) {
    e.preventDefault()
    const dropped = Array.from(e.dataTransfer.files)
    setFiles(prev => [...prev, ...dropped])
  }

  function handleFileSelect(e: React.ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(e.target.files || [])
    setFiles(prev => [...prev, ...selected])
    e.target.value = ''
  }

  function removeFile(index: number) {
    setFiles(prev => prev.filter((_, i) => i !== index))
  }

  async function handleCreate() {
    if (!name.trim()) { setError('请输入知识库名称'); return }
    const selectedEmbedding = embeddingModels.find(item => item.id === embeddingModelId)
    if (!selectedEmbedding) { setError('请选择一个已配置且可用的嵌入模型'); return }
    setCreating(true); setError('')

    try {
      // 构建分段配置
      const processingRule = {
        mode: chunkStrategy === 'parent_child' ? 'parent_child' : 'normal',
        segmentation: {
          separator: separator || '\n\n',
          max_tokens: maxTokens || 500,
          chunk_overlap: chunkOverlap,
          token_unit: tokenUnit,
          strategy: chunkStrategy,
          similarity_threshold: similarityThreshold,
          window_size: maxTokens,
          window_step: windowStep,
          parent_chunk_size: parentChunkSize,
          child_chunk_size: childChunkSize,
        },
        pre_processing_rules: [
          { id: 'remove_extra_spaces', enabled: removeExtraSpaces },
          { id: 'remove_urls_emails', enabled: removeUrlsEmails },
        ],
      }

      const kbRes = await fetch('/api/v1/knowledge-bases', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name,
          description,
          resource_scope: resourceScope,
          embedding_provider: selectedEmbedding.provider,
          embedding_model: selectedEmbedding.model,
          indexing_technique: indexingTechnique,
          parser_id: parserId,
          retrieval_model: {
            search_method: indexingTechnique === 'high_quality' ? 'semantic_search' : 'keyword_search',
            reranking_enable: rerankEnabled,
            rerank_model_id: rerankEnabled ? rerankModelId : '',
            top_k: topK,
          },
          processing_rule: processingRule,
        }),
      })

      if (!kbRes.ok) {
        let errMsg = `创建知识库失败 (${kbRes.status})`
        try {
          const errData = await kbRes.json()
          errMsg = errData.error || errData.detail || errMsg
        } catch {
          const errText = await kbRes.text().catch(() => '')
          if (errText) errMsg = errText
        }
        throw new Error(errMsg)
      }
      const kbData = await kbRes.json()

      // 上传文件或创建手动文档
      if (dataSource === 'upload' && files.length > 0) {
        let uploadErrors = []
        for (const file of files) {
          const formData = new FormData()
          formData.append('file', file)
          const uploadRes = await fetch(`/api/v1/knowledge-bases/${kbData.id}/documents/upload`, {
            method: 'POST',
            headers: csrfHeaders(),
            body: formData,
          })
          if (!uploadRes.ok) {
            const err = await uploadRes.json().catch(() => ({}))
            uploadErrors.push(`${file.name}: ${err.error || err.detail || '上传失败'}`)
          }
        }
        if (uploadErrors.length > 0) {
          setError(`文件上传失败: ${uploadErrors.join('; ')}`)
          setCreatedKbId(kbData.id)
          setStep('complete')
          return
        }
      } else if (dataSource === 'manual' && manualContent.trim()) {
        const manualRes = await fetch(`/api/v1/knowledge-bases/${kbData.id}/documents/manual`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: manualName || 'Manual Document', content: manualContent }),
        })
        if (!manualRes.ok) {
          const err = await manualRes.json().catch(() => ({}))
          throw new Error(err.error || err.detail || '文档创建失败')
        }
      }

      setCreatedKbId(kbData.id)
      setStep('complete')
    } catch (e: any) {
      setError(e.message || '创建失败')
    } finally {
      setCreating(false)
    }
  }

  const steps = [
    { key: 'source', label: '选择数据源', num: 1 },
    { key: 'process', label: '文本分段与清洗', num: 2 },
    { key: 'complete', label: '处理并完成', num: 3 },
  ]
  const currentIdx = steps.findIndex(x => x.key === step)
  const canNext = step === 'source'
    ? name.trim().length > 0 && Boolean(embeddingModelId)
    : step === 'process'
  const showSeparator = chunkStrategy === 'recursive'
  const showChunkSize = ['fixed_size', 'sentence', 'paragraph', 'recursive', 'semantic', 'late_chunking', 'sliding_window'].includes(chunkStrategy)
  const showOverlap = ['fixed_size', 'sentence', 'paragraph', 'recursive'].includes(chunkStrategy)

  return (
    <div className="wizardShell">
      {/* 顶部步骤条 */}
      <div className="wizardTopBar">
        <div className="wizardTopBarInner">
          <button className="wizardBack" onClick={onCancel}><ArrowLeft size={18} /></button>
          <div className="wizardSteps">
            {steps.map((s, i) => (
              <div key={s.key} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <div className={`wizardStepCircle ${step === s.key ? 'active' : currentIdx > i ? 'done' : ''}`}>
                  {currentIdx > i ? <Check size={14} /> : s.num}
                </div>
                <span className={`wizardStepLabel ${step === s.key ? 'active' : ''}`}>{s.label}</span>
                {i < steps.length - 1 && <div className="wizardStepLine" />}
              </div>
            ))}
          </div>
          <div style={{ width: 18 }} />
        </div>
      </div>

      {/* 内容区 */}
      <div className="wizardContent">
        {step === 'source' && (
          <>
            <div className="wizardField">
              <label>知识库名称 *</label>
              <input type="text" value={name} onChange={e => setName(e.target.value)} placeholder="例如：产品文档知识库" />
            </div>
            <div className="wizardField">
              <label>描述</label>
              <textarea value={description} onChange={e => setDescription(e.target.value)} placeholder="可选描述..." rows={2} style={{ resize: 'none' }} />
            </div>
            <div className="wizardField">
              <label>资源归属</label>
              <div className="wizardRadioGroup">
                <label className={resourceScope === 'team' ? 'active' : ''}><input checked={resourceScope === 'team'} name="knowledge-scope" type="radio" onChange={() => setResourceScope('team')} /><span>工作区团队共享</span><small>成员可查看，管理员与所有者管理删除。</small></label>
                <label className={resourceScope === 'personal' ? 'active' : ''}><input checked={resourceScope === 'personal'} name="knowledge-scope" type="radio" onChange={() => setResourceScope('personal')} /><span>个人归属</span><small>仅创建者与所有者/管理员可见。</small></label>
              </div>
            </div>

            <div className="wizardField">
              <label>嵌入模型 *</label>
              <select value={embeddingModelId} onChange={e => setEmbeddingModelId(e.target.value)}>
                {embeddingModels.map(model => <option key={model.id} value={model.id}>{model.name}{model.is_default ? '（默认）' : ''}</option>)}
              </select>
              {embeddingModels.length === 0 && <p style={{ margin: '6px 0 0', color: '#b45309', fontSize: 12 }}>未发现可用嵌入模型，请先到 <a href="/settings/models">模型供应商</a> 配置并启用。</p>}
            </div>

            <div className="wizardSectionTitle">选择数据源</div>
            <div className="wizardSourceGrid">
              <button type="button" className={`wizardSourceCard ${dataSource === 'upload' ? 'active' : ''}`} onClick={() => setDataSource('upload')}>
                <Upload size={18} />
                <h4>导入已有文本</h4>
                <p>上传 PDF/TXT/MD/Word/Excel 等文件</p>
              </button>
              <button type="button" className={`wizardSourceCard ${dataSource === 'manual' ? 'active' : ''}`} onClick={() => setDataSource('manual')}>
                <FileText size={18} />
                <h4>手动添加</h4>
                <p>直接输入或粘贴文本内容</p>
              </button>
            </div>

            {dataSource === 'upload' && (
              <>
                <div className="wizardSectionTitle" style={{ marginTop: 24 }}>上传文件 <span style={{ color: '#94a3b8', fontWeight: 400 }}>（可选，可创建后再上传）</span></div>
                <div
                  className="wizardDropZone"
                  onDrop={handleFileDrop}
                  onDragOver={e => e.preventDefault()}
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Upload size={28} color="#9ca3af" />
                  <p>拖放文件到此处，或点击选择文件</p>
                  <p style={{ fontSize: 12, color: '#9ca3af' }}>支持 PDF、TXT、Markdown、Word、Excel、HTML、CSV</p>
                </div>
                <input ref={fileInputRef} type="file" multiple accept=".txt,.md,.markdown,.mdx,.pdf,.docx,.doc,.xlsx,.xls,.htm,.html,.csv" onChange={handleFileSelect} style={{ display: 'none' }} />

                {files.length > 0 && (
                  <div className="wizardFileList">
                    {files.map((file, i) => (
                      <div key={i} className="wizardFileItem">
                        <div className="wizardFileItemInfo">
                          <File size={14} color="#6b7280" />
                          <span>{file.name}</span>
                          <span className="wizardFileItemSize">{(file.size / 1024).toFixed(1)} KB</span>
                        </div>
                        <button className="wizardFileItemDel" onClick={() => removeFile(i)}><Trash2 size={14} /></button>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}

            {dataSource === 'manual' && (
              <>
                <div className="wizardSectionTitle" style={{ marginTop: 24 }}>输入文本内容</div>
                <div className="wizardField">
                  <input type="text" value={manualName} onChange={e => setManualName(e.target.value)} placeholder="文档名称（可选）" />
                </div>
                <div className="wizardField">
                  <textarea value={manualContent} onChange={e => setManualContent(e.target.value)} placeholder="在此输入或粘贴文本内容..." rows={12} style={{ fontFamily: 'monospace', lineHeight: 1.6 }} />
                </div>
              </>
            )}


          </>
        )}

        {step === 'process' && (
          <div className="wizardProcessSplit">
            <aside className="wizardProcessRail">
              <div className="wizardProcessRailTitle">处理流程</div>
              {[
                ['01', '文本清洗', '去除噪声并规范文本'],
                ['02', 'PDF 解析', '识别版面、表格与正文'],
                ['03', '文本分块', '按策略生成检索单元'],
                ['04', '向量索引', '嵌入并建立检索索引'],
                ['05', '检索设置', '配置召回与重排序'],
              ].map(([num, title, desc]) => <div className="wizardProcessRailItem" key={num}>
                <span>{num}</span><div><strong>{title}</strong><small>{desc}</small></div>
              </div>)}
            </aside>
            <section className="wizardProcessConfig">
            <h2 style={{ fontSize: 18, fontWeight: 700, margin: '0 0 20px' }}>分段设置</h2>

            {/* 分块策略 */}
            <div className="pipelineChunk" style={{ marginBottom: 20 }}>
              <div className="wizardSectionTitle">分块策略 <span style={{ fontSize: 11, color: '#4f46e5' }}>递归分块（推荐）</span></div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10 }}>
                {CHUNK_STRATEGIES.map(([key, label, desc]) => <button key={key} type="button" className={`wizardSourceCard ${chunkStrategy === key ? 'active' : ''}`} onClick={() => setChunkStrategy(key)} style={{ textAlign: 'left', padding: 12 }}>
                  <h4 style={{ margin: '0 0 4px', fontSize: 13 }}>{label}{key === 'recursive' && ' · 推荐'}</h4><p style={{ margin: 0, fontSize: 11, color: '#6b7280' }}>{desc}</p>
                </button>)}
              </div>
            </div>

            {/* 仅呈现当前策略真正使用的参数，避免无关配置干扰。 */}
            {(showSeparator || showChunkSize || showOverlap) && <div className="pipelineChunk" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 12, marginBottom: 20, padding: 14, border: '1px solid #e0e7ff', borderRadius: 10, background: '#fafaff' }}>
              {showSeparator && <div className="wizardField">
                <label>分段标识符</label>
                <input type="text" value={separator} onChange={e => setSeparator(e.target.value)} placeholder={'\\n\\n'} />
              </div>}
              {showChunkSize && <div className="wizardField">
                <label>分段最大长度</label>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input type="number" value={maxTokens || ''} onChange={e => setMaxTokens(e.target.value === '' ? 0 : Number(e.target.value))} min={100} max={4000} style={{ flex: '1 1 0', minWidth: 0, width: 'auto' }} />
                  <select value={tokenUnit} onChange={e => setTokenUnit(e.target.value as 'characters' | 'tokens')} style={{ flex: '0 0 155px', width: 155, padding: '8px 6px', border: '1px solid #e5e7eb', borderRadius: 6, fontSize: 13, background: '#fff' }}>
                    <option value="characters">characters</option>
                    <option value="tokens">tokens</option>
                  </select>
                </div>
              </div>}
              {showOverlap && <div className="wizardField">
                <label>分段重叠长度</label>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input type="number" value={chunkOverlap || ''} onChange={e => setChunkOverlap(e.target.value === '' ? 0 : Number(e.target.value))} min={0} max={500} style={{ flex: '1 1 0', minWidth: 0, width: 'auto' }} />
                  <select value={tokenUnit} onChange={e => setTokenUnit(e.target.value as 'characters' | 'tokens')} style={{ flex: '0 0 155px', width: 155, padding: '8px 6px', border: '1px solid #e5e7eb', borderRadius: 6, fontSize: 13, background: '#fff' }}>
                    <option value="characters">characters</option>
                    <option value="tokens">tokens</option>
                  </select>
                </div>
              </div>}
            </div>}
            {chunkStrategy === 'newline' && <p className="pipelineChunk" style={{ margin: '-8px 0 20px', color: '#64748b', fontSize: 12 }}>换行符分割严格以每个非空行作为一个分块，不使用默认块大小或重叠长度；超长单行会保持完整。</p>}
            {chunkStrategy === 'semantic' && <div className="wizardField pipelineChunk" style={{ maxWidth: 360, marginBottom: 20 }}><label>主题变化阈值（越高越容易切分）</label><input type="range" min="0.1" max="0.95" step="0.05" value={similarityThreshold} onChange={e => setSimilarityThreshold(Number(e.target.value))} /><span>{similarityThreshold}</span></div>}
            {(chunkStrategy === 'sliding_window' || chunkStrategy === 'late_chunking') && <div className="wizardField pipelineChunk" style={{ maxWidth: 360, marginBottom: 20 }}><label>窗口步长</label><input type="number" value={windowStep} min={1} max={maxTokens} onChange={e => setWindowStep(Number(e.target.value))} /></div>}
            {chunkStrategy === 'parent_child' && <div className="pipelineChunk" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 12, marginBottom: 20, padding: 14, border: '1px solid #e0e7ff', borderRadius: 10, background: '#fafaff' }}>
              <div className="wizardField" style={{ marginBottom: 0 }}><label>父块大小（上下文）</label><div style={{ display: 'flex', gap: 6 }}><input type="number" value={parentChunkSize || ''} onChange={e => setParentChunkSize(e.target.value === '' ? 0 : Number(e.target.value))} min={500} style={{ flex: '1 1 0', minWidth: 0, width: 'auto' }} /><span style={{ flex: '0 0 90px', display: 'flex', alignItems: 'center', justifyContent: 'center', border: '1px solid #e5e7eb', borderRadius: 6, background: '#fff', color: '#475569', fontSize: 13 }}>characters</span></div></div>
              <div className="wizardField" style={{ marginBottom: 0 }}><label>子块大小（检索命中点）</label><div style={{ display: 'flex', gap: 6 }}><input type="number" value={childChunkSize || ''} onChange={e => setChildChunkSize(e.target.value === '' ? 0 : Number(e.target.value))} min={100} style={{ flex: '1 1 0', minWidth: 0, width: 'auto' }} /><span style={{ flex: '0 0 90px', display: 'flex', alignItems: 'center', justifyContent: 'center', border: '1px solid #e5e7eb', borderRadius: 6, background: '#fff', color: '#475569', fontSize: 13 }}>characters</span></div></div>
            </div>}

            {/* 文本预处理规则 */}
            <div className="pipelineClean" style={{ marginBottom: 20 }}>
              <div className="wizardSectionTitle">文本预处理规则</div>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '8px 0', cursor: 'pointer', fontSize: 13 }}>
                <input type="checkbox" checked={removeExtraSpaces} onChange={e => setRemoveExtraSpaces(e.target.checked)} style={{ width: 16, height: 16 }} />
                替换掉连续的空格、换行符和制表符
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '8px 0', cursor: 'pointer', fontSize: 13 }}>
                <input type="checkbox" checked={removeUrlsEmails} onChange={e => setRemoveUrlsEmails(e.target.checked)} style={{ width: 16, height: 16 }} />
                删除所有 URL 和电子邮件地址
              </label>
            </div>

            {/* PDF 解析器选择 */}
            <div className="pipelineParser" style={{ marginBottom: 20 }}>
              <div className="wizardSectionTitle">PDF 解析器</div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                <button
                  type="button"
                  className={`wizardSourceCard ${parserId === 'paddle_ocr' ? 'active' : ''}`}
                  onClick={() => setParserId('paddle_ocr')}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                    <span style={{ fontSize: 12 }}>📄</span>
                    <h4 style={{ margin: 0, fontSize: 13 }}>本地 PaddleOCR</h4>
                    <span style={{ fontSize: 10, background: '#eef2ff', color: '#4f46e5', padding: '1px 6px', borderRadius: 4 }}>默认</span>
                  </div>
                  <p style={{ margin: 0, fontSize: 12, color: '#6b7280' }}>
                    本地 OCR 引擎，无需联网，处理速度较快，适合常规文档
                  </p>
                </button>
                <button
                  type="button"
                  className={`wizardSourceCard ${parserId === 'mineru' ? 'active' : ''}`}
                  onClick={() => setParserId('mineru')}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                    <span style={{ fontSize: 12 }}>☁️</span>
                    <h4 style={{ margin: 0, fontSize: 13 }}>MinerU 在线解析</h4>
                  </div>
                  <p style={{ margin: 0, fontSize: 12, color: '#6b7280' }}>
                    调用 MinerU 在线 API，高精度版面分析、表格/公式识别，适合复杂文档
                  </p>
                </button>
              </div>
            </div>

            {/* 索引方式 */}
            <div className="pipelineIndex" style={{ marginBottom: 20 }}>
              <div className="wizardSectionTitle">索引方式</div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                <button type="button" className={`wizardSourceCard ${indexingTechnique === 'high_quality' ? 'active' : ''}`} onClick={() => setIndexingTechnique('high_quality')}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                    <span style={{ color: '#4f46e5', fontSize: 12 }}>✦</span>
                    <h4 style={{ margin: 0, fontSize: 13 }}>高质量</h4>
                    <span style={{ fontSize: 10, background: '#eef2ff', color: '#4f46e5', padding: '1px 6px', borderRadius: 4 }}>推荐</span>
                  </div>
                  <p style={{ margin: 0, fontSize: 12 }}>通过向量嵌入对文档进行深度语义检索，可以获得更准确的答案</p>
                </button>
                <button type="button" className={`wizardSourceCard ${indexingTechnique === 'economy' ? 'active' : ''}`} onClick={() => setIndexingTechnique('economy')}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                    <span style={{ fontSize: 12 }}>⚡</span>
                    <h4 style={{ margin: 0, fontSize: 13 }}>经济</h4>
                  </div>
                  <p style={{ margin: 0, fontSize: 12 }}>使用关键词进行检索，不会消耗 token，但会以牺牲检索质量为代价</p>
                </button>
              </div>
            </div>

            {/* 检索设置 */}
            <div className="pipelineRetrieval" style={{ marginBottom: 20 }}>
              <div className="wizardSectionTitle">检索设置</div>
              <div className="wizardField" style={{ maxWidth: 300 }}>
                <label>Top K</label>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  <input type="range" min={1} max={20} value={topK} onChange={e => setTopK(Number(e.target.value))} style={{ flex: 1 }} />
                  <span style={{ fontSize: 14, fontWeight: 600, minWidth: 20 }}>{topK}</span>
                </div>
              </div>

              {/* Rerank 模型 */}
              <div className="wizardField" style={{ marginTop: 16 }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                  <input type="checkbox" checked={rerankEnabled} onChange={e => setRerankEnabled(e.target.checked)} style={{ width: 16, height: 16 }} />
                  <span>启用 Rerank 重排序</span>
                </label>
                {rerankEnabled && (
                  <div style={{ marginTop: 8 }}>
                    <select
                      value={rerankModelId}
                      onChange={e => setRerankModelId(e.target.value)}
                      style={{ width: '100%', padding: '8px 10px', border: '1px solid #e5e7eb', borderRadius: 6, fontSize: 13, background: '#fff' }}
                    >
                      {rerankModels.length === 0 ? (
                        <option value="">暂无可用模型，请先在模型供应商页面配置</option>
                      ) : (
                        rerankModels.map(m => (
                          <option key={m.id} value={m.id}>
                            {m.name}{m.is_default ? ' (默认)' : ''}
                          </option>
                        ))
                      )}
                    </select>
                    <p style={{ margin: '4px 0 0', fontSize: 11, color: '#9ca3af' }}>
                      重排序可以提升检索结果的相关性，需要配置 Rerank 模型
                    </p>
                  </div>
                )}
              </div>
            </div>
            </section>
          </div>
        )}

        {step === 'complete' && (
          <div className="wizardComplete">
            <div className="wizardCompleteIcon"><Check size={30} /></div>
            <h2>知识库创建完成</h2>
            <p>文档正在后台处理中，你可以稍后查看处理结果。</p>
            <div className="wizardCompleteBtns">
              <button className="wizardBtn wizardBtnSecondary" onClick={onCancel}>返回列表</button>
              <button className="wizardBtn wizardBtnPrimary" onClick={() => window.location.href = `/knowledge/${createdKbId}`}>查看知识库</button>
            </div>
          </div>
        )}

        {error && <div className="wizardError"><AlertCircle size={16} />{error}</div>}

        {step !== 'complete' && (
          <div className="wizardFooter">
            <button className="wizardBtn wizardBtnSecondary" onClick={() => step === 'source' ? onCancel() : setStep('source')}>
              {step === 'source' ? '取消' : '上一步'}
            </button>
            <button
              className="wizardBtn wizardBtnPrimary"
              onClick={() => step === 'source' ? setStep('process') : handleCreate()}
              disabled={!canNext || creating}
            >
              {creating ? <><Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} /> 创建中...</> : step === 'source' ? <>下一步 <ArrowRight size={14} /></> : '创建知识库'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
