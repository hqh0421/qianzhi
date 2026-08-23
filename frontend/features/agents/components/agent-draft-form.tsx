import type { AgentDraftForm as AgentDraftFormValue } from '@/features/agents/model/agents'

type AgentDraftFormProps = {
  draft: AgentDraftFormValue
  generatedChanges: string[]
  generating: boolean
  generationHistory: string[]
  generationRequirement: string
  onCancel: () => void
  onDraftChange: (draft: AgentDraftFormValue) => void
  onEndIteration: () => void
  onGenerate: () => void
  onGenerationRequirementChange: (value: string) => void
  onSave: () => void
  saving: boolean
  show: boolean
}

export function AgentDraftForm({
  draft,
  generatedChanges,
  generating,
  generationHistory,
  generationRequirement,
  onCancel,
  onDraftChange,
  onEndIteration,
  onGenerate,
  onGenerationRequirementChange,
  onSave,
  saving,
  show,
}: AgentDraftFormProps) {
  if (!show) return null

  return (
    <div className="agentDraftForm">
      <div className="wide agentGenerateBar">
        <textarea placeholder={generationHistory.length ? '继续补充要求，例如：保留原配置，但增加结构化输出……' : '描述你希望智能体完成的任务，超级智能体会生成受约束草稿，确认后才保存和发布。'} value={generationRequirement} onChange={(event) => onGenerationRequirementChange(event.target.value)} />
        <button disabled={generating || !generationRequirement.trim()} onClick={onGenerate} type="button">{generating ? '生成中…' : generationHistory.length ? '按补充要求迭代' : '超级智能体生成草稿'}</button>
      </div>
      {generationHistory.length ? <div className="wide agentGenerationTrace">
        <span>已进行 {generationHistory.length} 轮生成</span>
        {generatedChanges.length ? <span>本轮变更：{generatedChanges.join('、')}</span> : <span>本轮内容无变化</span>}
        <button onClick={onEndIteration} type="button">结束迭代</button>
      </div> : null}
      <input placeholder="智能体名称" value={draft.name} onChange={(event) => onDraftChange({ ...draft, name: event.target.value })} />
      <input placeholder="分类，例如：市场营销" value={draft.category} onChange={(event) => onDraftChange({ ...draft, category: event.target.value })} />
      <input className="wide" placeholder="一句话说明它能完成什么" value={draft.description} onChange={(event) => onDraftChange({ ...draft, description: event.target.value })} />
      <textarea className="wide" placeholder="智能体指令：目标、边界、执行要求和输出格式" value={draft.instructions} onChange={(event) => onDraftChange({ ...draft, instructions: event.target.value })} />
      <input className="wide" placeholder="工具名称，多个用逗号分隔，例如 web_search, file_read" value={draft.toolNames} onChange={(event) => onDraftChange({ ...draft, toolNames: event.target.value })} />
      <input className="wide" placeholder="Workflow Tool 引用，多个用逗号分隔" value={draft.workflowRefs} onChange={(event) => onDraftChange({ ...draft, workflowRefs: event.target.value })} />
      <label className="agentDraftNumber">最大执行步数<input min={1} max={20} type="number" value={draft.maxSteps} onChange={(event) => onDraftChange({ ...draft, maxSteps: Number(event.target.value) })} /></label>
      <label className="agentDraftNumber">执行策略<select value={draft.executionStrategy} onChange={(event) => onDraftChange({
        ...draft,
        executionStrategy: event.target.value as AgentDraftFormValue['executionStrategy'],
      })}>
        <option value="auto">自适应（推荐）</option>
        <option value="react">ReAct（低延迟）</option>
        <option value="plan_and_execute">Plan-and-Execute（复杂任务）</option>
      </select></label>
      <div className="wide agentDraftActions">
        <button onClick={onCancel} type="button">取消</button>
        <button disabled={saving || !draft.name.trim() || !draft.description.trim() || !draft.instructions.trim()} onClick={onSave} type="button">{saving ? '保存中…' : draft.id ? '更新草稿' : '保存草稿'}</button>
      </div>
    </div>
  )
}
