'use client'

import { IterationSubgraphEditor } from './iteration-subgraph-editor'

type IterationConfig = {
  inputSelector?: string
  parallelism?: number
  iterationLimit?: number
  errorStrategy?: 'fail_fast' | 'continue_on_error'
  body?: {
    entryNodeId?: string
    nodes?: Array<{ id: string, type: string, title: string, config?: Record<string, unknown> }>
    edges?: Array<{ id?: string, source: string, target: string, sourceHandle?: string }>
  }
  outputSelector?: { nodeId?: string, output?: string }
}

function asConfig(value: unknown): IterationConfig {
  if (value && typeof value === 'object' && !Array.isArray(value)) return value as IterationConfig
  return {}
}

function defaultBody() {
  return {
    entryNodeId: 'iteration-template',
    nodes: [{
      id: 'iteration-template',
      type: 'template',
      title: '处理当前项',
      config: { template: '{{iteration.item}}' },
    }],
    edges: [],
  }
}

export function IterationConfigEditor({
  value,
  onChange,
}: {
  value: unknown
  onChange: (value: IterationConfig) => void
}) {
  const config = asConfig(value)
  const body = config.body
  const firstTemplate = body?.nodes?.find((node) => node.type === 'template')
  const template = typeof firstTemplate?.config?.template === 'string' ? firstTemplate.config.template : ''

  const patch = (next: Partial<IterationConfig>) => onChange({ ...config, ...next })
  const initialiseBody = () => onChange({
    ...config,
    body: defaultBody(),
    outputSelector: { nodeId: 'iteration-template', output: 'output' },
  })
  const updateTemplate = (nextTemplate: string) => {
    if (!body || !firstTemplate) return
    patch({
      body: {
        ...body,
        nodes: body.nodes?.map((node) => node.id === firstTemplate.id
          ? { ...node, config: { ...node.config, template: nextTemplate } }
          : node),
      },
    })
  }

  return (
    <div className="iterationConfigEditor">
      <div className="fieldRow">
        <label>列表输入</label>
        <input
          onChange={(event) => patch({ inputSelector: event.target.value })}
          placeholder="{{list_node.items}}"
          value={config.inputSelector || ''}
        />
      </div>
      <div className="fieldRow">
        <label>最大迭代数</label>
        <input
          min={1}
          onChange={(event) => patch({ iterationLimit: Math.max(1, Number(event.target.value) || 1) })}
          type="number"
          value={config.iterationLimit ?? 100}
        />
      </div>
      <div className="fieldRow">
        <label>并发数</label>
        <input
          min={1}
          onChange={(event) => patch({ parallelism: Math.max(1, Number(event.target.value) || 1) })}
          type="number"
          value={config.parallelism ?? 1}
        />
      </div>
      <div className="fieldRow">
        <label>失败策略</label>
        <select
          onChange={(event) => patch({ errorStrategy: event.target.value as IterationConfig['errorStrategy'] })}
          value={config.errorStrategy || 'fail_fast'}
        >
          <option value="fail_fast">任一元素失败即停止</option>
          <option value="continue_on_error">记录失败项并继续</option>
        </select>
      </div>

      {body ? (
        <div className="iterationBodyCard">
          <strong>内部处理子图</strong>
          <small>{`${body.nodes?.length || 0} 个节点，结果取自 ${config.outputSelector?.nodeId || '未选择'} · ${config.outputSelector?.output || 'output'}`}</small>
          <IterationSubgraphEditor value={body} onChange={(nextBody) => patch({ body: nextBody })} />
          {firstTemplate ? (
            <>
              <label>当前项处理模板</label>
              <textarea
                onChange={(event) => updateTemplate(event.target.value)}
                placeholder="{{iteration.item}}"
                rows={4}
                value={template}
              />
            </>
          ) : (
            <small>当前子图不含模板节点；可由 Copilot 或后续嵌套画布编辑。</small>
          )}
        </div>
      ) : (
        <button className="addFieldButton" onClick={initialiseBody} type="button">
          初始化内部处理子图
        </button>
      )}
    </div>
  )
}
