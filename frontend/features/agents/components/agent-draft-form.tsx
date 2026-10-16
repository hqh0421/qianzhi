'use client'

import { useEffect, useMemo, useState } from 'react'
import { X } from 'lucide-react'
import type { AgentDraftForm as AgentDraftFormValue } from '@/features/agents/model/agents'
import type { WorkspaceMcpServer, WorkspaceMcpTool } from '@/lib/agent-registry'
import { listWorkspaceMcpServers, listWorkspaceMcpTools } from '@/lib/agent-registry'
import { useToastStore } from '@/stores/toast'

// 与后端 workspace_mcp_service 的 _slug 一致：动态工具名 = mcp-{serverId}-{slug(tool.name)}
function mcpToolSlug(value: string) {
  const lowered = value.trim().replace(/[^a-zA-Z0-9]+/g, '-').replace(/^-+|-+$/g, '').toLowerCase()
  return lowered || 'tool'
}

type McpToolOption = { value: string; label: string; serverId: string; serverName: string }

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
  workspaceId?: string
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
  workspaceId = 'default',
}: AgentDraftFormProps) {
  const addToast = useToastStore((s) => s.addToast)
  const [mcpOptions, setMcpOptions] = useState<McpToolOption[]>([])
  const [showAdvancedTools, setShowAdvancedTools] = useState(false)

  const selectedToolNames = useMemo(
    () => draft.toolNames.split(',').map((item) => item.trim()).filter(Boolean),
    [draft.toolNames],
  )

  useEffect(() => {
    if (!show) return
    let cancelled = false
    Promise.all([listWorkspaceMcpTools(workspaceId), listWorkspaceMcpServers(workspaceId)])
      .then(([tools, servers]) => {
        if (cancelled) return
        const serverNameMap = Object.fromEntries(servers.map((server) => [server.id, server.name]))
        const options: McpToolOption[] = tools.map((tool) => {
          const dynamicName = `mcp-${tool.serverId}-${mcpToolSlug(tool.name)}`
          return {
            value: dynamicName,
            label: `${tool.title || tool.name}（${dynamicName}）`,
            serverId: tool.serverId,
            serverName: serverNameMap[tool.serverId] || tool.serverId,
          }
        })
        setMcpOptions(options)
      })
      .catch((error: unknown) => {
        const message = error instanceof Error ? error.message : '加载 MCP 工具目录失败'
        addToast('error', message)
      })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceId, show])

  const mcpGroups = useMemo(() => {
    const map = new Map<string, McpToolOption[]>()
    for (const option of mcpOptions) {
      const bucket = map.get(option.serverName) || []
      bucket.push(option)
      map.set(option.serverName, bucket)
    }
    return Array.from(map.entries())
  }, [mcpOptions])

  function setSelectedTools(names: string[]) {
    onDraftChange({ ...draft, toolNames: names.join(', ') })
  }

  function addTool(value: string) {
    if (!value || selectedToolNames.includes(value)) return
    setSelectedTools([...selectedToolNames, value])
  }

  function removeTool(name: string) {
    setSelectedTools(selectedToolNames.filter((item) => item !== name))
  }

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

      <div className="agentDraftSectionHead">基本信息</div>
      <div className="agentDraftRow">
        <input placeholder="智能体名称" value={draft.name} onChange={(event) => onDraftChange({ ...draft, name: event.target.value })} />
        <input placeholder="分类，例如：法律、市场营销" value={draft.category} onChange={(event) => onDraftChange({ ...draft, category: event.target.value })} />
      </div>
      <input className="wide" placeholder="一句话说明它能完成什么" value={draft.description} onChange={(event) => onDraftChange({ ...draft, description: event.target.value })} />

      <div className="agentDraftSectionHead">智能体指令</div>
      <textarea className="wide" placeholder="智能体指令：目标、边界、执行要求和输出格式" value={draft.instructions} onChange={(event) => onDraftChange({ ...draft, instructions: event.target.value })} />

      <div className="agentDraftSectionHead">能力配置</div>
      <div className="agentToolPicker">
        {selectedToolNames.length ? (
          <div className="agentToolChips">
            {selectedToolNames.map((name) => (
              <span className="agentToolChip" key={name}>
                {name}
                <button aria-label={`移除 ${name}`} onClick={() => removeTool(name)} type="button"><X size={12} /></button>
              </span>
            ))}
          </div>
        ) : (
          <div className="agentToolHint">尚未选择工具：从下拉添加工作区 MCP 工具，或展开高级输入手动填写内置工具名。</div>
        )}
        <select aria-label="添加 MCP 工具" onChange={(event) => { addTool(event.target.value); event.currentTarget.value = '' }} value="">
          <option value="" disabled>添加 MCP 工具…</option>
          {mcpGroups.map(([serverName, options]) => (
            <optgroup key={serverName} label={serverName}>
              {options.filter((option) => !selectedToolNames.includes(option.value)).map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </optgroup>
          ))}
        </select>
        {mcpOptions.length === 0 ? <div className="agentToolHint">当前工作区还没有已接入的 MCP 工具；可在「集成 → 自定义集成」接入内置服务。</div> : null}
        <details className="agentToolAdvanced" open={showAdvancedTools} onToggle={(event) => setShowAdvancedTools((event.target as HTMLDetailsElement).open)}>
          <summary>高级：手动输入工具名（内置工具 / 未列入目录的工具）</summary>
          <input className="wide" placeholder="工具名称，多个用逗号分隔，例如 web_search, file_read" value={draft.toolNames} onChange={(event) => onDraftChange({ ...draft, toolNames: event.target.value })} />
        </details>
      </div>
      <input className="wide" placeholder="Workflow Tool 引用，多个用逗号分隔" value={draft.workflowRefs} onChange={(event) => onDraftChange({ ...draft, workflowRefs: event.target.value })} />

      <div className="agentDraftSectionHead">高级设置</div>
      <div className="agentDraftRow">
        <label className="agentDraftNumber">最大执行步数<input min={1} max={20} type="number" value={draft.maxSteps} onChange={(event) => onDraftChange({ ...draft, maxSteps: Number(event.target.value) })} /></label>
        <label className="agentDraftNumber">执行策略<select value={draft.executionStrategy} onChange={(event) => onDraftChange({
          ...draft,
          executionStrategy: event.target.value as AgentDraftFormValue['executionStrategy'],
        })}>
          <option value="auto">自适应（推荐）</option>
          <option value="react">ReAct（低延迟）</option>
          <option value="plan_and_execute">Plan-and-Execute（复杂任务）</option>
        </select></label>
      </div>
      <div className="wide agentDraftActions">
        <button onClick={onCancel} type="button">取消</button>
        <button disabled={saving || !draft.name.trim() || !draft.description.trim() || !draft.instructions.trim()} onClick={onSave} type="button">{saving ? '保存中…' : draft.id ? '更新草稿' : '保存草稿'}</button>
      </div>
    </div>
  )
}
