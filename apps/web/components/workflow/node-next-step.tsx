'use client'

import { ArrowRight, Plus } from 'lucide-react'
import { useMemo, useState } from 'react'
import { getBlock } from '@/blocks/registry'
import { useWorkflowStore } from '@/stores/workflow'
import { useAvailableNextBlocks } from './use-available-next-blocks'

export function NodeNextStep({
  nodeId,
  blockType,
  sourceLabel,
}: {
  nodeId: string
  blockType: string
  sourceLabel: string
}) {
  const addConnectedBlock = useWorkflowStore((state) => state.addConnectedBlock)
  const edges = useWorkflowStore((state) => state.edges)
  const nodes = useWorkflowStore((state) => state.nodes)
  const selectNode = useWorkflowStore((state) => state.selectNode)
  const availableBlocks = useAvailableNextBlocks(blockType)
  const [selectedType, setSelectedType] = useState('')

  const options = useMemo(() => {
    return availableBlocks
      .slice()
      .sort((a, b) => a.priority.localeCompare(b.priority) || a.name.localeCompare(b.name, 'zh-CN'))
  }, [availableBlocks])

  const grouped = useMemo(() => {
    const labels: Record<string, string> = {
      trigger: '触发器',
      ai: '模型能力',
      logic: '逻辑控制',
      core: '数据处理',
      integration: '系统集成',
      communication: '输出通知',
    }

    return options.reduce<Record<string, typeof options>>((acc, block) => {
      const key = labels[block.category] || block.category
      acc[key] ||= []
      acc[key].push(block)
      return acc
    }, {})
  }, [options])

  const sourceNodeName = useMemo(() => {
    const sourceNode = nodes.find((node) => node.id === nodeId)
    return String((sourceNode?.data as { name?: string } | undefined)?.name || sourceLabel)
  }, [nodeId, nodes, sourceLabel])

  const defaultSourceHandle = useMemo(() => {
    return getBlock(blockType)?.outputs[0]?.id
  }, [blockType])

  const connectedNodes = useMemo(() => {
    return edges
      .filter((edge) => edge.source === nodeId)
      .map((edge) => {
        const targetNode = nodes.find((node) => node.id === edge.target)
        return targetNode ? {
          edgeId: edge.id,
          nodeId: targetNode.id,
          name: String((targetNode.data as { name?: string }).name || edge.target),
          blockType: String((targetNode.data as { blockType?: string }).blockType || ''),
          color: getBlock(String((targetNode.data as { blockType?: string }).blockType || ''))?.color || '#64748b',
        } : null
      })
      .filter((item): item is NonNullable<typeof item> => !!item)
  }, [edges, nodeId, nodes])

  if (!options.length || !defaultSourceHandle) {
    return (
      <div className="nodeNextStepCard disabled">
        <div className="nodeNextStepInline">
          <div className="nodeNextStepPort">{sourceLabel}</div>
          <div className="nodeNextStepPlaceholder">暂无可选节点</div>
        </div>
      </div>
    )
  }

  return (
    <div className="nodeNextStepCard">
      {connectedNodes.length ? (
        connectedNodes.map((item) => (
          <div className="nodeNextStepPath" key={item.edgeId}>
            <div className="nodeNextStepNode source">{sourceNodeName}</div>
            <div className="nodeNextStepArrow">
              <span />
              <ArrowRight size={13} />
            </div>
            <button
              className="nodeNextStepNode target"
              onClick={() => selectNode(item.nodeId)}
              type="button"
            >
              <i style={{ background: item.color }} />
              <span>{item.name}</span>
            </button>
          </div>
        ))
      ) : null}
      <div className="nodeNextStepPath">
        <div className="nodeNextStepNode source">{sourceNodeName}</div>
        <div className="nodeNextStepArrow">
          <span />
          <ArrowRight size={13} />
        </div>
        <div className="nodeNextStepPicker">
          <span className="nodeNextStepAddIcon">
            <Plus size={12} />
          </span>
          <select
            onChange={(event) => {
              const nextType = event.target.value
              setSelectedType(nextType)
              if (!nextType) return
              addConnectedBlock({
                prevNodeId: nodeId,
                blockType: nextType,
                sourceHandle: defaultSourceHandle,
              })
              setSelectedType('')
            }}
            value={selectedType}
          >
          <option value="">{connectedNodes.length ? '添加并行节点' : '选择下一步节点'}</option>
          {Object.entries(grouped).map(([group, blocks]) => (
            <optgroup key={group} label={group}>
              {blocks.map((block) => (
                <option key={block.type} value={block.type}>
                  {block.name}
                </option>
              ))}
            </optgroup>
          ))}
          </select>
        </div>
      </div>
    </div>
  )
}
