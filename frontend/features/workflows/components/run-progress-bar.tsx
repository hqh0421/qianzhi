export function RunProgressBar({ steps, totalNodes }: { steps: Array<{ nodeId: string; title: string; status: string }>; totalNodes: number }) {
  if (!totalNodes) return null
  const done = steps.filter((s) => s.status === 'succeeded' || s.status === 'failed' || s.status === 'skipped').length
  const current = steps.find((s) => s.status === 'running')
  const pct = Math.round((done / totalNodes) * 100)
  return (
    <div className="runProgressBar">
      <div className="runProgressTrack">
        <div className="runProgressFill" style={{ width: `${pct}%` }} />
      </div>
      <span className="runProgressText">
        {current ? `正在执行：${current.title}` : `已完成 ${done}/${totalNodes} 个节点`}
        <span className="runProgressPct">{pct}%</span>
      </span>
    </div>
  )
}
