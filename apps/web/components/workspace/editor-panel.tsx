'use client'

import { getWorkflowPlugin, workflowPlugins } from '@/lib/plugins'
import { NodeConfigForm } from './node-config-form'
import type { WorkflowDefinition, WorkflowNode, WorkflowNodeType } from '@/lib/workflows'

export function EditorPanel({
  downstreamNodes, onAddAfter, onAddBefore, onRenameNode, onDeleteEdge, onUpdateNodeConfig,
  selectedNode, selectedEdge, upstreamNodes, workflow
}: {
  downstreamNodes: WorkflowNode[]; onAddAfter: (type: WorkflowNodeType) => void
  onAddBefore: (type: WorkflowNodeType) => void; onRenameNode: (nodeId: string, title: string) => void
  onDeleteEdge: (edgeId: string) => void; onUpdateNodeConfig: (nodeId: string, config: Record<string, unknown>) => void
  selectedNode: WorkflowDefinition['nodes'][number] | null
  selectedEdge: WorkflowDefinition['edges'][number] | null
  upstreamNodes: WorkflowNode[]; workflow: WorkflowDefinition | null
}) {
  const plugin = selectedNode ? getWorkflowPlugin(selectedNode.type) : null
  const Icon = plugin?.icon

  return (
    <div className="editorContent">
      {selectedEdge ? (
        <>
          <div className="nodeConfigHeader">
            <span className="edgeBadge">↔</span>
            <div>
              <h3>连接线</h3>
              <small>{workflow?.nodes.find((n) => n.id === selectedEdge.source)?.title || selectedEdge.source} → {workflow?.nodes.find((n) => n.id === selectedEdge.target)?.title || selectedEdge.target}</small>
            </div>
          </div>
          <div className="nodeConfigForm">
            <label>来源节点<input readOnly value={workflow?.nodes.find((n) => n.id === selectedEdge.source)?.title || selectedEdge.source} /></label>
            <label>目标节点<input readOnly value={workflow?.nodes.find((n) => n.id === selectedEdge.target)?.title || selectedEdge.target} /></label>
            <button className="dangerButton" onClick={() => onDeleteEdge(selectedEdge.id)} type="button">删除这条连接</button>
          </div>
        </>
      ) : selectedNode && plugin && Icon ? (
        <>
          <div className="nodeConfigHeader">
            <span style={{ backgroundColor: plugin.accent }}><Icon size={16} /></span>
            <div><h3>{selectedNode.title}</h3><small>{plugin.label}</small></div>
          </div>
          <div className="nodeConfigTabs">
            <button className="active" type="button">设置</button>
            <button type="button">上次运行</button>
          </div>
          <div className="nodeConfigForm">
            <section className="nodeRelationSection">
              <strong>流程中的上一个节点</strong>
              <details>
                <summary>{upstreamNodes[0]?.title || '选择上一个节点'}</summary>
                <div className="quickAddRow">
                  {workflowPlugins.slice(0, 6).map((item) => {
                    const QIcon = item.icon
                    return <button key={`before-${item.type}`} onClick={() => onAddBefore(item.type)} title={`添加上游：${item.label}`} type="button"><QIcon size={13} />{item.label}</button>
                  })}
                </div>
              </details>
            </section>
            <section className="nodeRelationSection">
              <strong>流程中的下一个节点</strong>
              <details>
                <summary>{downstreamNodes[0]?.title || '选择下一个节点'}</summary>
                <div className="quickAddRow">
                  {workflowPlugins.slice(4, 10).map((item) => {
                    const QIcon = item.icon
                    return <button key={`after-${item.type}`} onClick={() => onAddAfter(item.type)} title={`添加下游：${item.label}`} type="button"><QIcon size={13} />{item.label}</button>
                  })}
                </div>
              </details>
            </section>
            <label>节点名称<input onChange={(e) => onRenameNode(selectedNode.id, e.target.value)} value={selectedNode.title} /></label>
            <label>节点类型<input readOnly value={plugin.label} /></label>
            <label>描述<textarea readOnly rows={3} value={selectedNode.description} /></label>
            <NodeConfigForm
              nodeType={selectedNode.type}
              config={selectedNode.config || {}}
              onChange={(config) => onUpdateNodeConfig(selectedNode.id, config)}
            />
          </div>
        </>
      ) : (
        <>
          <h3>工作流配置</h3>
          <pre>{workflow ? JSON.stringify(workflow, null, 2) : '未选择工作流。'}</pre>
        </>
      )}
    </div>
  )
}
