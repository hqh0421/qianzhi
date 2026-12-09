'use client'

import type { CSSProperties } from 'react'
import { memo, useCallback, useEffect, useRef, useState } from 'react'
import { Handle, Position, type NodeProps } from 'reactflow'
import {
  Check,
  Copy,
  Loader2,
  Minus,
  MoreHorizontal,
  Power,
  Trash2,
  X,
} from 'lucide-react'
import { getBlock, isFrozenBlockType } from '@/blocks/registry'
import { useWorkflowStore } from '@/stores/workflow'
import { BlockIcon } from './block-icon'
import { getNodeControlOutputPorts } from './dynamic-outputs'
import { NodeQuickAdd } from './node-quick-add'

type StepStatus = 'succeeded' | 'failed' | 'skipped' | 'running' | null

const CATEGORY_LABELS: Record<string, string> = {
  trigger: '触发',
  ai: 'AI',
  core: '数据',
  logic: '逻辑',
  integration: '集成',
  communication: '通知',
}

function WorkflowBlockComponent({ id, data, selected }: NodeProps) {
  const {
    blockType,
    name,
    color,
    icon,
    enabled,
    stepStatus,
    subBlockValues,
  } = data as {
    blockType: string
    name: string
    color: string
    icon: string
    enabled: boolean
    stepStatus: StepStatus
    subBlockValues?: Record<string, unknown>
  }

  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)
  const addBlock = useWorkflowStore((state) => state.addBlock)
  const removeBlock = useWorkflowStore((state) => state.removeBlock)
  const updateNodeData = useWorkflowStore((state) => state.updateNodeData)
  const config = getBlock(blockType)
  const outputs = getNodeControlOutputPorts(blockType, subBlockValues)
  const acceptsIncomingFlow = config?.flow?.acceptsIncoming ?? !['start', 'webhook', 'schedule_trigger'].includes(blockType)
  const emitsOutgoingFlow = config?.flow?.emitsOutgoing ?? blockType !== 'end'
  const targetHandle = config?.flow?.targetHandle || 'input'

  useEffect(() => {
    if (!menuOpen) return

    function handleClick(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [menuOpen])

  const handleCopy = useCallback(() => {
    setMenuOpen(false)
    const node = useWorkflowStore.getState().nodes.find((item) => item.id === id)
    if (node) {
      addBlock(blockType, {
        x: node.position.x + 28,
        y: node.position.y + 28,
      })
    }
  }, [addBlock, blockType, id])

  const handleDelete = useCallback(() => {
    setMenuOpen(false)
    removeBlock(id)
  }, [id, removeBlock])

  const handleToggle = useCallback(() => {
    setMenuOpen(false)
    updateNodeData(id, { enabled: !enabled })
  }, [enabled, id, updateNodeData])

  const StatusIcon = stepStatus === 'succeeded'
    ? Check
    : stepStatus === 'failed'
      ? X
      : stepStatus === 'skipped'
        ? Minus
        : stepStatus === 'running'
          ? Loader2
          : null

  const classNames = [
    'workflowNode',
    selected ? 'selected' : '',
    enabled ? '' : 'disabled',
    stepStatus ? `status-${stepStatus}` : '',
  ].filter(Boolean).join(' ')

  return (
    <div
      className={classNames}
      style={{ '--workflow-node-accent': color } as CSSProperties}
    >
      {acceptsIncomingFlow ? (
        <Handle
          className="workflowNodeHandle target"
          id={targetHandle}
          position={Position.Left}
          style={{ top: '50%' }}
          type="target"
        />
      ) : null}

      {emitsOutgoingFlow && outputs.map((output, index) => {
        const top = outputs.length === 1
          ? '50%'
          : `${22 + (56 * index) / Math.max(outputs.length - 1, 1)}%`
        return (
          <div key={`output-${output.id}`}>
            <Handle
              className="workflowNodeHandle source"
              id={output.id}
              position={Position.Right}
              style={{ top }}
              type="source"
            />
            <NodeQuickAdd
              blockType={blockType}
              nodeId={id}
              sourceHandle={output.id}
              top={top}
            />
          </div>
        )
      })}

      <header className="workflowNodeHeader">
        <BlockIcon className="workflowNodeIcon" color={color} icon={icon} size={16} />
        <div className="workflowNodeTitle">
          <strong title={name}>{name}</strong>
          <span>{CATEGORY_LABELS[config?.category || ''] || '节点'}</span>
        </div>

        {!enabled ? <span className="workflowNodeOff">已禁用</span> : null}
        {isFrozenBlockType(blockType) ? (
          <span className="workflowNodeLegacy" title="细粒度节点已冻结：可按原样运行与编辑参数，不可新增同类节点；建议迁移到计划/能力块编排">
            legacy
          </span>
        ) : null}
        {StatusIcon ? (
          <span className={`workflowNodeStatus ${stepStatus || ''}`}>
            <StatusIcon
              className={stepStatus === 'running' ? 'nodeStatusSpinner' : ''}
              size={14}
            />
          </span>
        ) : null}

        <div className="workflowNodeMenuWrap nodrag" ref={menuRef}>
          <button
            aria-expanded={menuOpen}
            aria-label="节点操作"
            className="nodeMenuButton"
            onClick={(event) => {
              event.stopPropagation()
              setMenuOpen((current) => !current)
            }}
            onMouseDown={(event) => event.stopPropagation()}
            type="button"
          >
            <MoreHorizontal size={15} />
          </button>
          {menuOpen ? (
            <div className="nodeMenu">
              <button onClick={handleCopy} type="button"><Copy size={13} />复制</button>
              <button onClick={handleToggle} type="button">
                <Power size={13} />{enabled ? '禁用' : '启用'}
              </button>
              <button className="danger" onClick={handleDelete} type="button">
                <Trash2 size={13} />删除
              </button>
            </div>
          ) : null}
        </div>
      </header>

      <div className="workflowNodeBody">
        <p>{config?.description || '配置并运行此节点'}</p>
      </div>
    </div>
  )
}

export const WorkflowBlock = memo(WorkflowBlockComponent)
