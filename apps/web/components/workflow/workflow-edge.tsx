'use client'

/**
 * 自定义 React Flow 连线组件（Dify 同款）。
 * 使用小曲率贝塞尔曲线，配合 ELK 布局减少交叉。
 */

import { memo } from 'react'
import { BaseEdge, getBezierPath, Position, type EdgeProps } from 'reactflow'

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
  selected,
}: EdgeProps) {
  const [edgePath] = getBezierPath({
    sourceX: sourceX - 8,
    sourceY,
    sourcePosition: sourcePosition || Position.Right,
    targetX: targetX + 8,
    targetY,
    targetPosition: targetPosition || Position.Left,
    curvature: 0.16,
  })

  return (
    <BaseEdge
      id={id}
      path={edgePath}
      markerEnd={markerEnd}
      style={{
        strokeWidth: selected ? 2.2 : 1.7,
        stroke: selected ? '#6172f3' : '#98a2b3',
        ...style,
      }}
    />
  )
}

export const WorkflowEdge = memo(WorkflowEdgeComponent)
