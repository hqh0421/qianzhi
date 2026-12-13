'use client'

import { useEffect, useRef, useState, type FormEvent } from 'react'
import Link from 'next/link'
import { ChevronDown, FileCheck2 } from 'lucide-react'
import { ApiError } from '@/lib/api'
import { conversationPath } from '@/lib/workspace-route'
import {
  listPlanRuns,
  reviewPlanDelivery,
  type PlanDelivery,
  type PlanDeliveryDecision,
  type PlanRun,
} from '@/lib/plans'

const RUN_STATUS_LABELS: Record<string, string> = {
  queued: '排队中',
  running: '执行中',
  succeeded: '执行成功',
  failed: '失败',
  cancelled: '已取消',
  interrupted: '已中断',
  filtered: '已过滤',
  budget_exhausted: '预算耗尽',
  waiting_approval: '等待审批',
}

const DELIVERY_LABELS = {
  pending: '待验收',
  accepted: '验收通过',
  returned: '已退回',
} as const

const PAGE_SIZE = 50
const MAX_REASON_LENGTH = 2000

function formatTime(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}

interface ReviewTarget {
  runId: string
  delivery: PlanDelivery
  decision: PlanDeliveryDecision
}

function ReviewDialog({ target, planId, onClose, onReviewed, onReload }: {
  target: ReviewTarget
  planId: string
  onClose: () => void
  onReviewed: (delivery: PlanDelivery) => void
  onReload: () => void
}) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [stale, setStale] = useState(false)
  const isReturn = target.decision === 'returned'

  useEffect(() => {
    const dialog = dialogRef.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || stale || (isReturn && !reason.trim())) return
    setBusy(true)
    setError('')
    try {
      const data = await reviewPlanDelivery(planId, target.runId, {
        decision: target.decision,
        contentHash: target.delivery.contentHash,
        ...(isReturn ? { reason: reason.trim() } : {}),
      })
      onReviewed(data.delivery)
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setStale(true)
        setError('成果或验收状态已变更。请重新加载本次运行后再核对。')
      } else if (err instanceof ApiError && [403, 404].includes(err.status)) {
        setStale(true)
        setError('当前成果不可验收。请重新加载本次运行以确认访问权限。')
      } else {
        setError(err instanceof Error ? err.message : '提交验收失败，请重试。')
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="plansReviewDialog"
      aria-labelledby="plansReviewTitle"
      aria-describedby="plansReviewDescription"
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) {
          if (stale) onReload()
          else onClose()
        }
      }}
    >
      <form className="plansReviewForm" onSubmit={(event) => void submit(event)}>
        <div className="plansDialogHeader">
          <div>
            <h3 id="plansReviewTitle">{isReturn ? '退回本次成果' : '确认通过验收'}</h3>
            <p id="plansReviewDescription">验收决定将记录到本次运行的当前成果。</p>
          </div>
        </div>
        {isReturn ? (
          <label className="plansReviewLabel">
            退回原因
            <textarea autoFocus required maxLength={MAX_REASON_LENGTH} rows={4} value={reason}
              onChange={(event) => setReason(event.target.value)} disabled={busy || stale} />
          </label>
        ) : null}
        {error ? <p className="plansReviewError" role="alert">{error}</p> : null}
        <div className="plansFormActions">
          {!stale ? <button className="plansButton" disabled={busy} type="button" onClick={onClose}>取消</button> : null}
          {stale ? (
            <button className="plansButton plansButtonPrimary" type="button" onClick={onReload}>重新加载运行</button>
          ) : (
            <button className="plansButton plansButtonPrimary" type="submit" disabled={busy || (isReturn && !reason.trim())}>
              {busy ? '正在提交…' : isReturn ? '确认退回' : '确认通过'}
            </button>
          )}
        </div>
      </form>
    </dialog>
  )
}

function RunResult({ run, onReview, onShowVersions }: {
  run: PlanRun
  onReview: (target: ReviewTarget) => void
  onShowVersions: (revision: number) => void
}) {
  const { delivery } = run
  return (
    <details className="plansRunEntry">
      <summary className="plansRunSummary">
        <span className={`planState planRun_${run.status}`}>{RUN_STATUS_LABELS[run.status] ?? '状态未知'}</span>
        {delivery ? (
          <span className={`planState plansDelivery_${delivery.state}`}>{DELIVERY_LABELS[delivery.state]}</span>
        ) : run.status === 'succeeded' ? (
          <span className="planState">{run.delivery === undefined ? '验收状态未知' : '暂无可查看成果'}</span>
        ) : null}
        <span className="plansRunTime">{run.startedAt ? formatTime(run.startedAt) : '尚未开始'}</span>
        <span className="plansRunExpand">
          <span className="plansRunExpandClosed">查看详情</span>
          <span className="plansRunExpandOpen">收起详情</span>
          <ChevronDown size={14} aria-hidden="true" />
        </span>
      </summary>
      <div className="plansRunBody">
        <dl className="plansRunFacts">
          <div><dt>运行编号</dt><dd>{run.id}</dd></div>
          <div>
            <dt>批准版本</dt>
            <dd><button className="plansInlineButton" type="button" onClick={() => onShowVersions(run.planRevision)}>v{run.planRevision} · 查看版本线</button></dd>
          </div>
          <div><dt>版本指纹</dt><dd>{run.contentHash || '暂无记录'}</dd></div>
          <div>
            <dt>执行依据</dt>
            <dd>{run.conversationId ? (
              <Link className="plansInlineButton" href={conversationPath(run.conversationId)}>查看运行会话</Link>
            ) : '暂无运行会话'}</dd>
          </div>
          {run.finishedAt ? <div><dt>结束时间</dt><dd>{formatTime(run.finishedAt)}</dd></div> : null}
        </dl>
        {run.terminalReason ? <p className="plansRunOutcome">结束原因 · {run.terminalReason}</p> : null}
        {delivery ? (
          <section className="plansDeliveryPanel" aria-label="本次成果">
            <h3><FileCheck2 size={17} aria-hidden="true" /> 本次成果</h3>
            <div className="plansDeliveryContent">{delivery.content}</div>
            {delivery.reviewedAt ? (
              <p className="plansRunOutcome">{DELIVERY_LABELS[delivery.state]} · {formatTime(delivery.reviewedAt)}</p>
            ) : null}
            {delivery.reviewedBy ? <p className="plansRunOutcome">验收人编号 · {delivery.reviewedBy}</p> : null}
            {delivery.reason ? <p className="plansRunOutcome">退回原因 · {delivery.reason}</p> : null}
            {delivery.state === 'pending' && delivery.canReview ? (
              <div className="plansDeliveryActions">
                <button className="plansButton" type="button" onClick={() => onReview({ runId: run.id, delivery, decision: 'returned' })}>退回</button>
                <button className="plansButton plansButtonPrimary" type="button" onClick={() => onReview({ runId: run.id, delivery, decision: 'accepted' })}>通过验收</button>
              </div>
            ) : null}
            {delivery.state === 'pending' && !delivery.canReview ? <p className="plansRunOutcome">当前账号无验收权限。</p> : null}
          </section>
        ) : run.status === 'succeeded' ? (
          <p className="plansRunOutcome">{run.delivery === undefined ? '此记录未提供成果验收状态。' : '未找到可查看的成果。'}</p>
        ) : null}
      </div>
    </details>
  )
}

export function PlanRunResults({ planId, onShowVersions }: { planId: string; onShowVersions: (revision: number) => void }) {
  const [data, setData] = useState<{ runs: PlanRun[]; total: number } | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [offset, setOffset] = useState(0)
  const [refresh, setRefresh] = useState(0)
  const [target, setTarget] = useState<ReviewTarget | null>(null)

  useEffect(() => {
    const abort = new AbortController()
    void listPlanRuns(planId, offset, PAGE_SIZE, abort.signal).then((result) => {
      if (!abort.signal.aborted) setData(result)
    }).catch((err: unknown) => {
      if (!abort.signal.aborted) setError(err instanceof Error ? err.message : '请稍后再试。')
    })
    return () => abort.abort()
  }, [planId, offset, refresh])

  function loadPage(nextOffset: number) {
    setData(null)
    setError('')
    setNotice('')
    setOffset(nextOffset)
    setRefresh((current) => current + 1)
  }

  if (error) {
    return (
      <div className="plansRunFeedback">
        <p role="alert">运行加载失败 · {error}</p>
        <button className="plansButton" type="button" onClick={() => loadPage(offset)}>重试</button>
      </div>
    )
  }
  if (!data) return <p className="plansEmpty" role="status">正在加载运行…</p>
  if (data.total === 0) return <p className="plansEmpty">暂无运行记录。</p>

  return (
    <div className="plansRuns">
      <div className="plansRunNavigation">
        <span>共 {data.total} 次运行</span>
        <button className="plansButton" type="button" onClick={() => loadPage(offset)}>刷新运行</button>
      </div>
      {notice ? <p className="plansRunOutcome" role="status">{notice}</p> : null}
      {data.runs.map((run) => (
        <RunResult key={run.id} run={run} onReview={setTarget} onShowVersions={onShowVersions} />
      ))}
      {data.total > PAGE_SIZE ? (
        <div className="plansRunNavigation">
          <button className="plansButton" type="button" disabled={offset === 0} onClick={() => loadPage(offset - PAGE_SIZE)}>上一页</button>
          <button className="plansButton" type="button" disabled={offset + PAGE_SIZE >= data.total} onClick={() => loadPage(offset + PAGE_SIZE)}>下一页</button>
        </div>
      ) : null}
      {target ? (
        <ReviewDialog
          target={target}
          planId={planId}
          onClose={() => setTarget(null)}
          onReload={() => {
            setTarget(null)
            loadPage(offset)
          }}
          onReviewed={(delivery) => {
            setData((current) => current && ({
              ...current,
              runs: current.runs.map((run) => run.id === target.runId ? { ...run, delivery } : run),
            }))
            setNotice(`已记录验收决定 · ${DELIVERY_LABELS[delivery.state]}`)
            setTarget(null)
          }}
        />
      ) : null}
    </div>
  )
}
