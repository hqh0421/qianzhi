'use client'

/**
 * 工作流画布组件（参考 Sim canvas.tsx + Dify 模式切换）。
 * 基于 React Flow，集成 Zustand store，支持手/框选模式切换。
 */

import { useCallback, useState, useEffect } from 'react'
import ReactFlow, {
  Background,
  ReactFlowProvider,
  ReactFlowInstance,
  Connection,
  BackgroundVariant,
} from 'reactflow'
import 'reactflow/dist/style.css'

import { useWorkflowStore } from '@/stores/workflow'
import { useCanvasStore } from '@/stores/canvas'
import { WorkflowBlock } from './workflow-block'
import { WorkflowEdge } from './workflow-edge'

const nodeTypes = { 'workflow-block': WorkflowBlock }
const edgeTypes = { default: WorkflowEdge }

function CanvasInner({ onNodeSelect }: { onNodeSelect?: (nodeId: string) => void }) {
  const setReactFlowInstance = useCanvasStore((s) => s.setReactFlowInstance)
  const { nodes, edges, onNodesChange, onEdgesChange, addEdge: storeAddEdge, addBlock, selectNode } =
    useWorkflowStore()
  const mode = useCanvasStore((s) => s.mode)
  const setMode = useCanvasStore((s) => s.setMode)

  const onConnect = useCallback(
    (connection: Connection) => {
      storeAddEdge(connection)
    },
    [storeAddEdge]
  )

  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault()
    event.dataTransfer.dropEffect = 'move'
  }, [])

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault()
      const type = event.dataTransfer.getData('application/reactflow')
      const instance = useCanvasStore.getState().reactFlowInstance
      if (!type || !instance) return

      const position = instance.screenToFlowPosition({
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
      onNodeSelect?.(node.id)
    },
    [onNodeSelect, selectNode]
  )

  const onPaneClick = useCallback(() => {
    selectNode(null)
  }, [selectNode])

  // 键盘快捷键：H 切换手模式，V 切换框选模式
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return
      if (e.key === 'h' || e.key === 'H') setMode('hand')
      if (e.key === 'v' || e.key === 'V') setMode('pointer')
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [setMode])

  return (
    <div style={{ width: '100%', height: '100%', cursor: mode === 'hand' ? 'grab' : 'default' }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onDragOver={onDragOver}
        onDrop={onDrop}
        onNodeClick={onNodeClick}
        onInit={(instance) => setReactFlowInstance(instance)}
        onPaneClick={onPaneClick}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        fitView
        proOptions={{ hideAttribution: true }}
        deleteKeyCode="Delete"
        // 手模式：拖拽平移画布；框选模式：拖拽框选节点
        panOnDrag={mode === 'hand'}
        selectionOnDrag={mode === 'pointer'}
        panOnScroll={mode === 'pointer'}
        selectionKeyCode={null}
        multiSelectionKeyCode="Meta"
        defaultEdgeOptions={{ type: 'default', animated: false }}
      >
        <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="#e5e7eb" />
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
