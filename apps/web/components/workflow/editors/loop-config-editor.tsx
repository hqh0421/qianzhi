'use client'

import { IterationSubgraphEditor, type Body } from './iteration-subgraph-editor'

type LoopConfig = {
  initialValue?: unknown
  maxIterations?: number
  stopWhen?: { operator?: 'equals' | 'not_equals' | 'contains' | 'truthy' | 'empty', value?: unknown }
  body?: Body
  outputSelector?: { nodeId?: string, output?: string }
}

function asConfig(value: unknown): LoopConfig {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as LoopConfig : {}
}

function defaultBody(): Body {
  return {
    entryNodeId: 'loop-template',
    nodes: [{ id: 'loop-template', type: 'template', title: '处理本轮结果', config: { template: '{{loop.previous}}' } }],
    edges: [],
  }
}

export function LoopConfigEditor({ value, onChange }: { value: unknown, onChange: (value: LoopConfig) => void }) {
  const config = asConfig(value)
  const condition = config.stopWhen || { operator: 'equals' as const, value: 'done' }
  const patch = (next: Partial<LoopConfig>) => onChange({ ...config, ...next })
  const initialiseBody = () => onChange({ ...config, body: defaultBody(), outputSelector: { nodeId: 'loop-template', output: 'output' } })

  return <div className="iterationConfigEditor">
    <div className="fieldRow"><label>初始值</label><input onChange={(event) => patch({ initialValue: event.target.value })} placeholder="{{start.input}}" value={String(config.initialValue ?? '')} /></div>
    <div className="fieldRow"><label>最大循环次数</label><input min={1} max={100} onChange={(event) => patch({ maxIterations: Math.min(100, Math.max(1, Number(event.target.value) || 1)) })} type="number" value={config.maxIterations ?? 10} /></div>
    <div className="fieldRow"><label>退出条件</label><select onChange={(event) => patch({ stopWhen: { ...condition, operator: event.target.value as NonNullable<LoopConfig['stopWhen']>['operator'] } })} value={condition.operator || 'equals'}><option value="equals">结果等于</option><option value="not_equals">结果不等于</option><option value="contains">结果包含</option><option value="truthy">结果为真</option><option value="empty">结果为空</option></select></div>
    {!['truthy', 'empty'].includes(condition.operator || '') ? <div className="fieldRow"><label>条件值</label><input onChange={(event) => patch({ stopWhen: { ...condition, value: event.target.value } })} value={String(condition.value ?? '')} /></div> : null}
    {config.body ? <div className="iterationBodyCard"><strong>循环体子图</strong><small>{(config.body.nodes?.length || 0) + ' 个节点；本轮结果取自 ' + (config.outputSelector?.nodeId || '未选择') + ' · ' + (config.outputSelector?.output || 'output')}</small><IterationSubgraphEditor value={config.body} onChange={(body) => patch({ body })} /></div> : <button className="addFieldButton" onClick={initialiseBody} type="button">初始化循环体子图</button>}
  </div>
}
