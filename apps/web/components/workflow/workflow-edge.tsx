'use client'

/**
 * 自定义 React Flow 连线组件（参考 Sim workflow-edge.tsx 简化版）。
 * 带箭头的贝塞尔曲线。
 */

import { memo } from 'react'
import { BaseEdge, getBezierPath, type EdgeProps } from 'reactflow'

function WorkflowEdgeComponent({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  style = {},
  markerEnd,
}: EdgeProps) {
  const [edgePath] = getBezierPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
  })

  return (
    <BaseEdge
      id={id}
      path={edgePath}
      markerEnd={markerEnd}
      style={{
        strokeWidth: 2,
        stroke: '#94a3b8',
        ...style,
      }}
    />
  )
}

export const WorkflowEdge = memo(WorkflowEdgeComponent)
