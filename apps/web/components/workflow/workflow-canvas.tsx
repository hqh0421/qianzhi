'use client'

/**
 * 工作流画布组件（参考 Sim canvas.tsx 简化版）。
 * 基于 React Flow，集成 Zustand store 的节点和连线。
 */

import { useCallback, useState } from 'react'
import ReactFlow, {
  Background,
  Controls,
  ReactFlowProvider,
  ReactFlowInstance,
  Connection,
  addEdge,
  BackgroundVariant,
} from 'reactflow'
import 'reactflow/dist/style.css'

import { useWorkflowStore } from '@/stores/workflow'
import { WorkflowBlock } from './workflow-block'
import { WorkflowEdge } from './workflow-edge'

// 注册自定义节点和连线类型
const nodeTypes = { 'workflow-block': WorkflowBlock }
const edgeTypes = { default: WorkflowEdge }

function CanvasInner({ onNodeSelect }: { onNodeSelect?: (nodeId: string) => void }) {
  const [reactFlowInstance, setReactFlowInstance] = useState<ReactFlowInstance | null>(null)
  const { nodes, edges, setNodes, setEdges, onNodesChange, onEdgesChange, addBlock, selectNode } =
    useWorkflowStore()

  const onConnect = useCallback(
    (connection: Connection) => {
      setEdges(addEdge({ ...connection, type: 'default', animated: false }, edges))
    },
    [edges, setEdges]
  )

  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault()
    event.dataTransfer.dropEffect = 'move'
  }, [])

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault()
      const type = event.dataTransfer.getData('application/reactflow')
      if (!type || !reactFlowInstance) return

      const position = reactFlowInstance.screenToFlowPosition({
        x: event.clientX,
        y: event.clientY,
      })

      addBlock(type, position)
    },
    [addBlock, reactFlowInstance]
  )

  const onNodeClick = useCallback(
    (_: React.MouseEvent, node: { id: string }) => {
      selectNode(node.id)
      onNodeSelect?.(node.id)
    },
    [onNodeSelect, selectNode]
  )

  const onPaneClick = useCallback(() => {
    selectNode(null)
  }, [selectNode])

  return (
    <div style={{ width: '100%', height: '100%' }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onDragOver={onDragOver}
        onDrop={onDrop}
        onNodeClick={onNodeClick}
        onInit={setReactFlowInstance}
        onPaneClick={onPaneClick}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        fitView
        proOptions={{ hideAttribution: true }}
        deleteKeyCode="Delete"
        defaultEdgeOptions={{ type: 'default', animated: false }}
      >
        <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="#e5e7eb" />
        <Controls />
      </ReactFlow>
    </div>
  )
}

export function WorkflowCanvas({ onNodeSelect }: { onNodeSelect?: (nodeId: string) => void }) {
  return (
    <ReactFlowProvider>
      <CanvasInner onNodeSelect={onNodeSelect} />
    </ReactFlowProvider>
  )
}
