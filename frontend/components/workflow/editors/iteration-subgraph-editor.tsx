'use client'

import { useMemo } from 'react'
import ReactFlow, { addEdge, applyEdgeChanges, applyNodeChanges, Background, Controls, type Connection, type Edge, type Node, type OnEdgesChange, type OnNodesChange } from 'reactflow'
import 'reactflow/dist/style.css'

export type BodyNode = { id: string, type: string, title: string, config?: Record<string, unknown>, position?: { x: number, y: number } }
export type BodyEdge = Edge
export type Body = { entryNodeId?: string, nodes?: BodyNode[], edges?: BodyEdge[] }

const DEFAULTS: Record<string, { title: string, config: Record<string, unknown> }> = {
  template: { title: '文本处理', config: { template: '{{iteration.item}}' } },
  datetime: { title: '获取当前时间', config: {} },
  variable: { title: '变量赋值', config: { variableName: 'itemResult', value: '{{iteration.item}}' } },
}

export function IterationSubgraphEditor({ value, onChange }: { value: Body, onChange: (value: Body) => void }) {
  const body = value || {}
  const nodes = useMemo<Node[]>(() => (body.nodes || []).map((node, index) => ({
    id: node.id,
    type: 'default',
    position: node.position || { x: 24 + index * 180, y: 54 },
    data: { label: `${node.title} · ${node.type}` },
  })), [body.nodes])
  const edges = (body.edges || []) as Edge[]

  const persistNodes = (nextNodes: Node[]) => onChange({
    ...body,
    nodes: nextNodes.map((flowNode) => {
      const source = (body.nodes || []).find((node) => node.id === flowNode.id)
      return { ...(source || { id: flowNode.id, type: 'template', title: '文本处理', config: {} }), position: flowNode.position }
    }),
  })
  const onNodesChange: OnNodesChange = (changes) => persistNodes(applyNodeChanges(changes, nodes))
  const onEdgesChange: OnEdgesChange = (changes) => onChange({ ...body, edges: applyEdgeChanges(changes, edges) })
  const onConnect = (connection: Connection) => onChange({ ...body, edges: addEdge({ ...connection, id: `iteration-edge-${Date.now()}` }, edges) })
  const addNode = (type: keyof typeof DEFAULTS) => {
    const id = `iteration-${type}-${Date.now()}`
    const template = DEFAULTS[type]
    const nextNodes = [...(body.nodes || []), {
      id,
      type,
      title: template.title,
      config: template.config,
      position: { x: 40 + (body.nodes || []).length * 180, y: 54 },
    }]
    onChange({ ...body, entryNodeId: body.entryNodeId || id, nodes: nextNodes })
  }

  return (
    <div className="iterationSubgraphEditor">
      <div className="iterationSubgraphToolbar">
        <span>内部子图</span>
        <button onClick={() => addNode('template')} type="button">+ 文本处理</button>
        <button onClick={() => addNode('datetime')} type="button">+ 当前时间</button>
        <button onClick={() => addNode('variable')} type="button">+ 变量</button>
      </div>
      <div className="iterationSubgraphCanvas">
        <ReactFlow
          edges={edges}
          fitView
          nodes={nodes}
          onConnect={onConnect}
          onEdgesChange={onEdgesChange}
          onNodesChange={onNodesChange}
          proOptions={{ hideAttribution: true }}
        >
          <Background gap={16} size={1} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <small>拖动节点调整内部布局；从节点连接点拖线以定义执行顺序。删除节点或连线会直接保存到迭代容器。</small>
    </div>
  )
}
