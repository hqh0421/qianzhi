'use client'

import { useEffect, useRef, useState } from 'react'
import { ExternalLink, Loader2, RotateCcw, Sparkles } from 'lucide-react'
import { getCurrentUser } from '@/lib/auth-session'
import {
  adoptCandidate,
  getOptimization,
  listOptimizations,
  listReleases,
  rollbackRelease,
  startOptimization,
} from '@/features/agents/api/optimization'
import type { OptimizationDetail } from '@/features/agents/api/optimization'

const ACTIVE_STATUSES = new Set(['queued', 'running'])
const POLL_INTERVAL_MS = 3000
const MINGJIAN_BASE_URL = process.env.NEXT_PUBLIC_MINGJIAN_BASE_URL || ''

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : '操作失败，请稍后重试'
}

/**
 * 期一优化面板：只对平台运营可见。客户只做两个决定 —— 发起、采纳（或回滚）。
 * 任务集、基线、候选、盲评、报告全在后端编排，这里只轮询一次状态接口。
 */
export function OptimizationPanel() {
  const [allowed, setAllowed] = useState(false)
  const [detail, setDetail] = useState<OptimizationDetail | null>(null)
  const [history, setHistory] = useState<OptimizationDetail[]>([])
  const [hasRelease, setHasRelease] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    let cancelled = false
    void (async () => {
      try {
        const user = await getCurrentUser()
        if (cancelled || !user?.is_platform_operator) return
        setAllowed(true)
        const rows = await listOptimizations()
        if (cancelled) return
        setHistory(rows)
        setDetail(rows[0] ?? null)
        if (rows[0]) {
          const releases = await listReleases(rows[0].subagentId)
          if (!cancelled) setHasRelease(releases.some((item) => item.status === 'active'))
        }
      } catch {
        // 面板是增强能力，探测失败不打断智能体主页面
      }
    })()
    return () => {
      cancelled = true
      mounted.current = false
    }
  }, [])

  useEffect(() => {
    if (!detail || !ACTIVE_STATUSES.has(detail.status)) return
    const timer = window.setInterval(() => {
      void (async () => {
        try {
          const next = await getOptimization(detail.id)
          if (!mounted.current) return
          setDetail(next)
          setHistory((items) => items.map((item) => (item.id === next.id ? next : item)))
        } catch (pollError) {
          if (mounted.current) setError(errorMessage(pollError))
        }
      })()
    }, POLL_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [detail?.id, detail?.status])

  if (!allowed) return null

  const active = Boolean(detail && ACTIVE_STATUSES.has(detail.status))
  const percent = detail?.progress?.percent ?? 0
  const eligible = detail?.eligibleCandidateIds ?? []

  async function handleStart() {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const result = await startOptimization({})
      if (!result.dispatched) {
        setError(result.message || '任务队列不可用，优化未开始')
        return
      }
      const next = await getOptimization(result.id)
      setDetail(next)
      setHistory((items) => [next, ...items.filter((item) => item.id !== next.id)].slice(0, 10))
    } catch (startError) {
      setError(errorMessage(startError))
    } finally {
      setBusy(false)
    }
  }

  async function handleAdopt() {
    if (!detail?.candidateExperimentId || !eligible.length) return
    setBusy(true)
    setError('')
    try {
      await adoptCandidate(detail.candidateExperimentId, eligible[0])
      setHasRelease(true)
      setNotice('已采纳，生成新发布版本；如需恢复可一键回滚')
    } catch (adoptError) {
      setError(errorMessage(adoptError))
    } finally {
      setBusy(false)
    }
  }

  async function handleRollback() {
    if (!detail) return
    setBusy(true)
    setError('')
    try {
      await rollbackRelease(detail.subagentId)
      setNotice('已回滚到上一个发布版本')
    } catch (rollbackError) {
      setError(errorMessage(rollbackError))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="optimizationPanel" aria-labelledby="optimization-title">
      <div className="agentsSectionHeading">
        <div>
          <span className="agentsSectionEyebrow"><Sparkles size={13} /> 平台运营</span>
          <h2 id="optimization-title">智能体优化</h2>
          <p>一键跑完整评估，结论出来后由你决定是否采纳；引擎内部步骤无需干预。</p>
        </div>
        <button className="agentPrimaryButton" type="button" disabled={busy || active} onClick={() => void handleStart()}>
          {active ? <Loader2 size={14} className="optimizationSpin" /> : <Sparkles size={14} />}
          {active ? '优化进行中' : '开始优化'}
        </button>
      </div>

      {detail ? (
        <div className="optimizationCard">
          <div className="optimizationRow">
            <span className="optimizationStage">{detail.progress?.stageLabel || detail.phase}</span>
            <span className={`optimizationStatus status-${detail.status}`}>
              {detail.status === 'succeeded' ? '已完成' : detail.status === 'failed' ? '未通过' : '进行中'}
            </span>
          </div>
          <div className="optimizationBar" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
            <span className="optimizationBarFill" style={{ width: `${percent}%` }} />
          </div>

          {detail.errorMessage ? (
            <p className="optimizationError">{detail.errorMessage}</p>
          ) : detail.status === 'succeeded' ? (
            <p className="optimizationConclusion">
              {detail.recommendationLabel || '评估完成'}
              {eligible.length ? '，可采纳本次优化结果' : '，本次没有满足门禁的候选'}
            </p>
          ) : (
            <p className="optimizationHint">引擎正在建立基线、生成候选并做成对盲评，完成后会自动给出结论。</p>
          )}

          <div className="optimizationActions">
            {detail.status === 'succeeded' && eligible.length ? (
              <button className="agentPrimaryButton" type="button" disabled={busy} onClick={() => void handleAdopt()}>
                采纳优化结果
              </button>
            ) : null}
            {hasRelease ? (
              <button className="optimizationSecondaryButton" type="button" disabled={busy} onClick={() => void handleRollback()}>
                <RotateCcw size={13} /> 回滚上一版本
              </button>
            ) : null}
            {MINGJIAN_BASE_URL ? (
              <a className="optimizationLink" href={`${MINGJIAN_BASE_URL}/datasets`} target="_blank" rel="noreferrer">
                评测详情 <ExternalLink size={12} />
              </a>
            ) : null}
          </div>

          {notice ? <p className="optimizationNotice">{notice}</p> : null}
          {error ? <p className="optimizationError">{error}</p> : null}
        </div>
      ) : null}

      {history.length > 1 ? (
        <details className="optimizationHistory">
          <summary>历史优化记录（{history.length}）</summary>
          <ul>
            {history.map((item) => (
              <li key={item.id}>
                <span>{item.createdAt ? new Date(item.createdAt).toLocaleString('zh-CN') : item.id}</span>
                <span>{item.status === 'succeeded' ? item.recommendationLabel || '已完成' : item.status}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  )
}
