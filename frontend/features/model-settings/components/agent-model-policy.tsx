'use client'

import { useEffect, useMemo, useState } from 'react'
import type { ModelCatalog } from '@/lib/model-catalog'
import { getAgentModelPolicy, saveAgentModelPolicy, type AgentModelPolicy } from '@/features/model-settings/api/model-settings'

const defaultPolicy: AgentModelPolicy = {
  mainModelId: '', plannerModelId: '', executorModelId: '', reviewerModelId: '',
  hardGateRetryLimit: 2, humanReviewThreshold: 0.7,
}

const roles = [
  { key: 'mainModelId', label: '主智能体', description: '理解目标、委派任务并生成最终答复' },
  { key: 'plannerModelId', label: '规划器', description: '为复杂任务生成和修订执行计划' },
  { key: 'executorModelId', label: '执行器', description: '专业子智能体调用工具并形成结果' },
  { key: 'reviewerModelId', label: '验收器', description: '基于压缩摘要和证据链进行三态验收' },
] as const

export default function AgentModelPolicyPanel({ catalog }: { catalog: ModelCatalog }) {
  const [policy, setPolicy] = useState(defaultPolicy)
  const [saving, setSaving] = useState(false)
  const [feedback, setFeedback] = useState('')
  const models = useMemo(() => catalog.providers.flatMap(provider => provider.models
    .filter(model => model.enabled && model.type === 'llm')
    .map(model => ({ id: model.id, label: `${provider.name} / ${model.name || model.modelId}` }))), [catalog])

  useEffect(() => {
    void getAgentModelPolicy().then(data => data.policy && setPolicy(data.policy))
  }, [])

  async function save() {
    setSaving(true)
    setFeedback('')
    try {
      const data = await saveAgentModelPolicy(policy)
      if (!data.policy) throw new Error(data.error || '保存智能体模型策略失败')
      setPolicy(data.policy)
      setFeedback('智能体模型策略已保存')
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : '保存智能体模型策略失败')
    } finally {
      setSaving(false)
    }
  }

  return <section className="agentModelPolicyPanel">
    <div className="regionHead agentPolicyHead">
      <div><h2>智能体模型策略</h2><p>按职责选择模型；留空、停用或不可用时自动继承工作区默认 LLM。</p></div>
      <button className="primaryButton" disabled={saving} onClick={() => void save()} type="button">{saving ? '保存中…' : '保存策略'}</button>
    </div>
    <div className="agentPolicyGrid">
      {roles.map(role => <label className="agentPolicyRole" key={role.key}>
        <span><strong>{role.label}</strong><small>{role.description}</small></span>
        <select value={policy[role.key]} onChange={event => setPolicy(current => ({ ...current, [role.key]: event.target.value }))}>
          <option value="">继承工作区默认 LLM</option>
          {models.map(model => <option key={model.id} value={model.id}>{model.label}</option>)}
        </select>
      </label>)}
    </div>
    <div className="agentPolicyFoot">
      <span>硬校验失败最多自动纠错 <strong>2 次</strong>；认知验收置信度低于 <strong>70%</strong> 时请求用户确认。</span>
      {feedback ? <span role="status">{feedback}</span> : null}
    </div>
  </section>
}
