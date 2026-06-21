'use client'

import { useState, useRef } from 'react'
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

interface CreateWizardProps {
  onCreated: () => void
  onCancel: () => void
}

type Step = 'source' | 'process' | 'complete'

export default function CreateWizard({ onCreated, onCancel }: CreateWizardProps) {
  const [step, setStep] = useState<Step>('source')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [manualContent, setManualContent] = useState('')
  const [manualName, setManualName] = useState('')
  const [dataSource, setDataSource] = useState<'upload' | 'manual'>('upload')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const [createdKbId, setCreatedKbId] = useState('')
  const fileInputRef = useRef<HTMLInputElement>(null)

  // 嵌入模型配置
  const [embeddingProvider, setEmbeddingProvider] = useState<'openai' | 'ollama'>('openai')
  const [embeddingModel, setEmbeddingModel] = useState('text-embedding-3-small')

  // Step 2: 分段配置
  const [separator, setSeparator] = useState('\\n\\n')
  const [maxTokens, setMaxTokens] = useState(500)
  const [chunkOverlap, setChunkOverlap] = useState(50)
  const [tokenUnit, setTokenUnit] = useState<'characters' | 'tokens'>('characters')
  const [removeExtraSpaces, setRemoveExtraSpaces] = useState(true)
  const [removeUrlsEmails, setRemoveUrlsEmails] = useState(false)
  const [indexingTechnique, setIndexingTechnique] = useState<'high_quality' | 'economy'>('high_quality')
  const [topK, setTopK] = useState(5)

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
    setCreating(true); setError('')

    try {
      // 构建分段配置
      const processingRule = {
        segmentation: {
          separator: separator || '\n\n',
          max_tokens: maxTokens,
          chunk_overlap: chunkOverlap,
          token_unit: tokenUnit,
        },
        pre_processing_rules: [
          { id: 'remove_extra_spaces', enabled: removeExtraSpaces },
          { id: 'remove_urls_emails', enabled: removeUrlsEmails },
        ],
      }

      const kbRes = await fetch('/api/knowledge', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name,
          description,
          embedding_provider: embeddingProvider,
          embedding_model: embeddingModel,
          indexing_technique: indexingTechnique,
          retrieval_model: {
            search_method: indexingTechnique === 'high_quality' ? 'semantic_search' : 'keyword_search',
            reranking_enable: false,
            top_k: topK,
          },
          processing_rule: processingRule,
        }),
      })

      const kbData = await kbRes.json()
      if (!kbRes.ok) {
        throw new Error(kbData.error || kbData.detail || `创建知识库失败 (${kbRes.status})`)
      }

      // 上传文件或创建手动文档
      if (dataSource === 'upload' && files.length > 0) {
        let uploadErrors = []
        for (const file of files) {
          const formData = new FormData()
          formData.append('file', file)
          const uploadRes = await fetch(`/api/knowledge/${kbData.id}/documents`, { method: 'POST', body: formData })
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
        const manualRes = await fetch(`/api/knowledge/${kbData.id}/documents/manual`, {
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
    ? (dataSource === 'manual' ? manualContent.trim().length > 0 : files.length > 0) && name.trim().length > 0
    : step === 'process'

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

            <div className="wizardSectionTitle">嵌入模型</div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 20 }}>
              <div className="wizardField">
                <label>模型来源</label>
                <select
                  value={embeddingProvider}
                  onChange={e => {
                    const v = e.target.value as 'openai' | 'ollama'
                    setEmbeddingProvider(v)
                    setEmbeddingModel(v === 'ollama' ? 'bge-m3' : 'text-embedding-3-small')
                  }}
                  style={{ padding: '8px 12px', border: '1px solid #e5e7eb', borderRadius: 6, fontSize: 13, background: '#fff' }}
                >
                  <option value="openai">OpenAI (需要 API Key)</option>
                  <option value="ollama">Ollama (本地免费)</option>
                </select>
              </div>
              <div className="wizardField">
                <label>嵌入模型</label>
                <select
                  value={embeddingModel}
                  onChange={e => setEmbeddingModel(e.target.value)}
                  style={{ padding: '8px 12px', border: '1px solid #e5e7eb', borderRadius: 6, fontSize: 13, background: '#fff' }}
                >
                  {embeddingProvider === 'openai' ? (
                    <>
                      <option value="text-embedding-3-small">text-embedding-3-small (推荐)</option>
                      <option value="text-embedding-3-large">text-embedding-3-large</option>
                      <option value="text-embedding-ada-002">text-embedding-ada-002</option>
                    </>
                  ) : (
                    <>
                      <option value="bge-m3">bge-m3 (推荐)</option>
                      <option value="nomic-embed-text">nomic-embed-text</option>
                      <option value="all-minilm">all-minilm</option>
                    </>
                  )}
                </select>
              </div>
            </div>
            {embeddingProvider === 'openai' && (
              <div style={{ padding: '10px 14px', background: '#fef3c7', borderRadius: 8, marginBottom: 20, fontSize: 12, color: '#92400e' }}>
                <strong>提示：</strong>使用 OpenAI 嵌入模型需要在 <a href="/settings/models" style={{ color: '#d97706', textDecoration: 'underline' }}>模型设置</a> 中配置 API Key。
                如无需消耗额度，可选择 <strong>Ollama (本地免费)</strong>。
              </div>
            )}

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
                <div className="wizardSectionTitle" style={{ marginTop: 24 }}>上传文件</div>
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
          <>
            <h2 style={{ fontSize: 18, fontWeight: 700, margin: '0 0 20px' }}>分段设置</h2>

            {/* 分段模式 */}
            <div style={{ marginBottom: 20 }}>
              <div className="wizardSourceCard active" style={{ cursor: 'default' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                  <div style={{ width: 28, height: 28, borderRadius: '50%', background: '#eef2ff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#4f46e5' }}>
                    <FileText size={14} />
                  </div>
                  <div>
                    <h4 style={{ margin: 0 }}>通用</h4>
                    <p style={{ margin: 0, fontSize: 12, color: '#6b7280' }}>通用文本分块模式，检索和召回时均是整段召回</p>
                  </div>
                </div>
              </div>
            </div>

            {/* 分段参数 */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 12, marginBottom: 20 }}>
              <div className="wizardField">
                <label>分段标识符</label>
                <input type="text" value={separator} onChange={e => setSeparator(e.target.value)} placeholder={'\\n\\n'} />
              </div>
              <div className="wizardField">
                <label>分段最大长度</label>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input type="number" value={maxTokens} onChange={e => setMaxTokens(Number(e.target.value))} min={100} max={4000} style={{ flex: 1 }} />
                  <select value={tokenUnit} onChange={e => setTokenUnit(e.target.value as 'characters' | 'tokens')} style={{ padding: '8px 6px', border: '1px solid #e5e7eb', borderRadius: 6, fontSize: 13, background: '#fff' }}>
                    <option value="characters">characters</option>
                    <option value="tokens">tokens</option>
                  </select>
                </div>
              </div>
              <div className="wizardField">
                <label>分段重叠长度</label>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input type="number" value={chunkOverlap} onChange={e => setChunkOverlap(Number(e.target.value))} min={0} max={500} style={{ flex: 1 }} />
                  <select value={tokenUnit} onChange={e => setTokenUnit(e.target.value as 'characters' | 'tokens')} style={{ padding: '8px 6px', border: '1px solid #e5e7eb', borderRadius: 6, fontSize: 13, background: '#fff' }}>
                    <option value="characters">characters</option>
                    <option value="tokens">tokens</option>
                  </select>
                </div>
              </div>
            </div>

            {/* 文本预处理规则 */}
            <div style={{ marginBottom: 20 }}>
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

            {/* 父子分段 */}
            <div style={{ padding: '14px 16px', background: '#f9fafb', borderRadius: 10, marginBottom: 20 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <div style={{ width: 28, height: 28, borderRadius: '50%', background: '#e0e7ff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#4f46e5', fontSize: 12, fontWeight: 700 }}>
                  父
                </div>
                <div>
                  <div style={{ fontSize: 13, fontWeight: 600 }}>父子分段</div>
                  <div style={{ fontSize: 12, color: '#6b7280' }}>使用父分段模式时，子块将被检索，父块用作上下文</div>
                </div>
              </div>
            </div>

            {/* 索引方式 */}
            <div style={{ marginBottom: 20 }}>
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
            <div style={{ marginBottom: 20 }}>
              <div className="wizardSectionTitle">检索设置</div>
              <div className="wizardField" style={{ maxWidth: 300 }}>
                <label>Top K</label>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  <input type="range" min={1} max={20} value={topK} onChange={e => setTopK(Number(e.target.value))} style={{ flex: 1 }} />
                  <span style={{ fontSize: 14, fontWeight: 600, minWidth: 20 }}>{topK}</span>
                </div>
              </div>
            </div>
          </>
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
