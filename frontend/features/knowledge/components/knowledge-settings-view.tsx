import type { Dispatch, SetStateAction } from 'react'
import { STRATEGY_HELP } from '@/features/knowledge/model/knowledge-detail'
import type {
  KnowledgeBase,
  KnowledgeModelConfigItem,
  KnowledgeProcessRule,
  KnowledgeReindexResult,
} from '@/features/knowledge/model/knowledge-detail'

interface KnowledgeSettingsViewProps {
  kb: KnowledgeBase
  setKb: Dispatch<SetStateAction<KnowledgeBase | null>>
  kbName: string
  setKbName: Dispatch<SetStateAction<string>>
  kbDesc: string
  setKbDesc: Dispatch<SetStateAction<string>>
  embeddingModels: KnowledgeModelConfigItem[]
  rerankModels: KnowledgeModelConfigItem[]
  parserId: string
  setParserId: Dispatch<SetStateAction<string>>
  processRule: KnowledgeProcessRule
  setProcessRule: Dispatch<SetStateAction<KnowledgeProcessRule>>
  selectedStrategy: string
  showRuleSeparator: boolean
  showRuleChunkSize: boolean
  showRuleOverlap: boolean
  retrievalMethod: string
  setRetrievalMethod: Dispatch<SetStateAction<string>>
  retrievalTopK: number
  setRetrievalTopK: Dispatch<SetStateAction<number>>
  retrievalScoreThreshold: number
  setRetrievalScoreThreshold: Dispatch<SetStateAction<number>>
  retrievalScoreThresholdEnabled: boolean
  setRetrievalScoreThresholdEnabled: Dispatch<SetStateAction<boolean>>
  retrievalRerankEnabled: boolean
  setRetrievalRerankEnabled: Dispatch<SetStateAction<boolean>>
  retrievalRerankModelId: string
  setRetrievalRerankModelId: Dispatch<SetStateAction<string>>
  retrievalVectorWeight: number
  setRetrievalVectorWeight: Dispatch<SetStateAction<number>>
  retrievalKeywordWeight: number
  setRetrievalKeywordWeight: Dispatch<SetStateAction<number>>
  reindexing: boolean
  reindexResult: KnowledgeReindexResult | null
  reindexAll: () => void
  hasUnsavedChanges: boolean
  saving: boolean
  showSaveConfirm: () => void
  loadKb: () => void
  loadProcessRule: () => void
}

export function KnowledgeSettingsView(props: KnowledgeSettingsViewProps) {
  const {
    kb, setKb, kbName, setKbName, kbDesc, setKbDesc,
    embeddingModels, rerankModels, parserId, setParserId,
    processRule, setProcessRule, selectedStrategy,
    showRuleSeparator, showRuleChunkSize, showRuleOverlap,
    retrievalMethod, setRetrievalMethod, retrievalTopK, setRetrievalTopK,
    retrievalScoreThreshold, setRetrievalScoreThreshold,
    retrievalScoreThresholdEnabled, setRetrievalScoreThresholdEnabled,
    retrievalRerankEnabled, setRetrievalRerankEnabled,
    retrievalRerankModelId, setRetrievalRerankModelId,
    retrievalVectorWeight, setRetrievalVectorWeight,
    retrievalKeywordWeight, setRetrievalKeywordWeight,
    reindexing, reindexResult, reindexAll, hasUnsavedChanges, saving,
    showSaveConfirm, loadKb, loadProcessRule,
  } = props

  return (            <div className="kdSettingsPageWrapper">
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
  )
}