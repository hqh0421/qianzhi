'use client'

/**
 * 工作流画布组件（参考 Sim canvas.tsx 简化版）。
 * 基于 React Flow，集成 Zustand store 的节点和连线。
 */

import { useCallback, useRef } from 'react'
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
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

function CanvasInner() {
  const reactFlowWrapper = useRef<HTMLDivElement>(null)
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
      if (!type) return

      const reactFlowInstance = (reactFlowWrapper.current as any)?.__reactFlowInstance as ReactFlowInstance
      if (!reactFlowInstance) return

      const position = reactFlowInstance.screenToFlowPosition({
        x: event.clientX,
        y: event.clientY,
      })

      addBlock(type, position)
    },
    [addBlock]
  )

  const onNodeClick = useCallback(
    (_: React.MouseEvent, node: { id: string }) => {
      selectNode(node.id)
    },
    [selectNode]
  )

  const onPaneClick = useCallback(() => {
    selectNode(null)
  }, [selectNode])

  return (
    <div ref={reactFlowWrapper} style={{ width: '100%', height: '100%' }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onDragOver={onDragOver}
        onDrop={onDrop}
        onNodeClick={onNodeClick}
        onPaneClick={onPaneClick}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        fitView
        deleteKeyCode="Delete"
        defaultEdgeOptions={{ type: 'default', animated: false }}
      >
        <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="#e5e7eb" />
        <Controls />
        <MiniMap
          nodeStrokeWidth={3}
          zoomable
          pannable
          style={{ border: '1px solid #e5e7eb', borderRadius: 8 }}
        />
      </ReactFlow>
    </div>
  )
}

export function WorkflowCanvas() {
  return (
    <ReactFlowProvider>
      <CanvasInner />
    </ReactFlowProvider>
  )
}
