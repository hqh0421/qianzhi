'use client'

import { ChevronDown, MoreHorizontal, Search, Trash2, Upload } from 'lucide-react'
import type { WorkflowRun } from '@/lib/workflows'

const terminalLabels = { logs: '运行日志', output: '输出结果', input: '输入数据' } as const
const statusLabels = { idle: '等待', running: '运行中', succeeded: '已完成', failed: '失败' } as const

export function TerminalPanel({
  terminalTab,
  workflowInput,
  workflowRun,
  onTerminalTabChange,
  onWorkflowInputChange
}: {
  terminalTab: 'logs' | 'output' | 'input'
  workflowInput: string
  workflowRun: WorkflowRun | null
  onTerminalTabChange: (tab: 'logs' | 'output' | 'input') => void
  onWorkflowInputChange: (value: string) => void
}) {
  return (
    <div className="terminalPanel">
      <div className="terminalTabs">
        {(['logs', 'output', 'input'] as const).map((tab) => (
          <button className={terminalTab === tab ? 'active' : ''} key={tab} onClick={() => onTerminalTabChange(tab)} type="button">
            {terminalLabels[tab]}
          </button>
        ))}
        <div className="terminalActions">
          <Search size={16} /><Trash2 size={16} /><Upload size={16} /><MoreHorizontal size={16} /><ChevronDown size={16} />
        </div>
      </div>
      <div className="terminalBody">
        {terminalTab === 'logs' && (
          <div className="logsPane">
            {(workflowRun?.steps || []).length ? (
              workflowRun?.steps.map((step, index) => (
                <button key={`${step.nodeId}-${index}`} type="button">
                  <span className={`logIcon type-${step.type}`}>{index + 1}</span>
                  <strong>{step.title}</strong>
                  <small>{statusLabels[step.status]}</small>
                </button>
              ))
            ) : <p>暂无运行日志。</p>}
          </div>
        )}
        {terminalTab === 'output' && (
          <div className="outputPane"><pre>{workflowRun?.output || '运行工作流后可查看输出结果。'}</pre></div>
        )}
        {terminalTab === 'input' && (
          <div className="inputPane"><textarea onChange={(event) => onWorkflowInputChange(event.target.value)} rows={7} value={workflowInput} /></div>
        )}
      </div>
    </div>
  )
}
