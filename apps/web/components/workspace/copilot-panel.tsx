'use client'

import { FormEvent, useEffect, useState, useRef } from 'react'
import {
  Activity,
  AlertTriangle,
  Check,
  Cpu,
  FileJson,
  Link2,
  Loader2,
  Mic,
  Plus,
  Send,
  Sparkles,
  Upload,
  Workflow,
} from 'lucide-react'
import type { WorkflowDefinition } from '@/lib/workflows'

const workflowSuggestions = ['接入企业微信通知', '增加知识库检索节点', '改成工作日 9 点运行', '把结果写入客户表']

const GENERATION_STEPS = [
  { icon: Sparkles, label: '分析需求', desc: '理解你的业务场景...' },
  { icon: Cpu, label: '规划节点', desc: '选择最佳节点组合...' },
  { icon: Workflow, label: '编排流程', desc: '生成工作流结构...' },
  { icon: Link2, label: '连接节点', desc: '配置执行路径...' },
  { icon: FileJson, label: '优化配置', desc: '校验参数与输出...' },
]

export function CopilotPanel({
  workflow,
  workflowPrompt,
  workflowError,
  isGeneratingWorkflow,
  onGenerateWorkflow,
  onWorkflowPromptChange,
}: {
  workflow: WorkflowDefinition | null
  workflowPrompt: string
  workflowError: string
  isGeneratingWorkflow: boolean
  onGenerateWorkflow: (event?: FormEvent<HTMLFormElement>) => void
  onWorkflowPromptChange: (value: string) => void
}) {
  const [activeStep, setActiveStep] = useState(-1)
  const [completedSteps, setCompletedSteps] = useState<number[]>([])
  const [showResult, setShowResult] = useState(false)
  const transcriptRef = useRef<HTMLDivElement>(null)

  // 生成进度动画
  useEffect(() => {
    if (!isGeneratingWorkflow) {
      if (activeStep >= 0) {
        // 生成完成，快速完成剩余步骤
        setCompletedSteps(GENERATION_STEPS.map((_, i) => i))
        setActiveStep(-1)
        setTimeout(() => setShowResult(true), 400)
        setTimeout(() => {
          setCompletedSteps([])
          setShowResult(false)
        }, 2000)
      }
      return
    }

    // 重置状态
    setActiveStep(0)
    setCompletedSteps([])
    setShowResult(false)

    let step = 0
    const timers: NodeJS.Timeout[] = []

    const scheduleNext = () => {
      if (step < GENERATION_STEPS.length - 1) {
        const delay = 800 + Math.random() * 1200
        timers.push(
          setTimeout(() => {
            setCompletedSteps((prev) => [...prev, step])
            step++
            setActiveStep(step)
            scheduleNext()
          }, delay)
        )
      }
    }
    scheduleNext()

    return () => timers.forEach(clearTimeout)
  }, [isGeneratingWorkflow])

  // 自动滚动到底部
  useEffect(() => {
    if (transcriptRef.current) {
      transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight
    }
  }, [activeStep, completedSteps, showResult])

  const generating = isGeneratingWorkflow

  return (
    <div className={`copilotContent ${generating ? 'copilotGenerating' : ''}`}>
      <div className="copilotTranscript" ref={transcriptRef}>
        {/* ── 生成前/完成后的内容 ── */}
        {!generating && (
          <>
            <h2>{workflow?.name || '千智工作流助手'}</h2>
            {workflow && !showResult ? (
              <>
                <p>{workflow.description}</p>
                <p>
                  我已经把你的需求拆成 {workflow.nodes.length} 个可执行节点，并连接成一条初版流程。你可以继续让我增加企业微信、知识库、审批、邮件或数据表节点。
                </p>
              </>
            ) : !showResult ? (
              <p>告诉我你想自动化的业务流程，我会生成工作流节点、连接关系和可运行的初始配置。</p>
            ) : null}
          </>
        )}

        {/* ── 生成中动画 ── */}
        {generating && (
          <div className="generationContainer">
            <div className="generationHeader">
              <div className="generationAvatar">
                <Sparkles size={18} />
              </div>
              <div>
                <div className="generationTitle">千智正在为你生成工作流</div>
                <div className="generationSubtitle">预计需要 10-30 秒</div>
              </div>
            </div>

            <div className="generationSteps">
              {GENERATION_STEPS.map((step, index) => {
                const StepIcon = step.icon
                const isCompleted = completedSteps.includes(index)
                const isActive = activeStep === index
                const isPending = index > activeStep && !isCompleted

                return (
                  <div
                    key={index}
                    className={`generationStep ${isCompleted ? 'completed' : ''} ${isActive ? 'active' : ''} ${isPending ? 'pending' : ''}`}
                  >
                    <div className="stepIcon">
                      {isCompleted ? (
                        <Check size={14} />
                      ) : isActive ? (
                        <Loader2 size={14} className="spin" />
                      ) : (
                        <StepIcon size={14} />
                      )}
                    </div>
                    <div className="stepContent">
                      <span className="stepLabel">{step.label}</span>
                      {isActive && <span className="stepDesc">{step.desc}</span>}
                    </div>
                    {isCompleted && <span className="stepDone">完成</span>}
                  </div>
                )
              })}
            </div>

            {/* 节点骨架动画 */}
            <div className="generationSkeleton">
              <div className="skeletonNode sn1" />
              <div className="skeletonEdge se1" />
              <div className="skeletonNode sn2" />
              <div className="skeletonEdge se2" />
              <div className="skeletonNode sn3" />
            </div>
          </div>
        )}

        {/* ── 生成完成动画 ── */}
        {showResult && (
          <div className="generationComplete">
            <div className="completeIcon">
              <Check size={20} />
            </div>
            <span>工作流生成完成</span>
          </div>
        )}

        {workflowError ? (
          <div className="copilotError">
            <AlertTriangle size={16} />
            {workflowError}
          </div>
        ) : null}

        {!generating && !showResult && (
          <div className="followUps">
            <span>常用追问</span>
            {workflowSuggestions.map((suggestion, index) => (
              <button key={suggestion} onClick={() => onWorkflowPromptChange(`${workflowPrompt}\n${suggestion}`)} type="button">
                <small>{index + 1}</small>
                {suggestion}
                <span>&rarr;</span>
              </button>
            ))}
          </div>
        )}
      </div>

      <form className={`copilotComposer ${generating ? 'composerDisabled' : ''}`} onSubmit={onGenerateWorkflow}>
        <textarea
          onChange={(event) => onWorkflowPromptChange(event.target.value)}
          placeholder={generating ? '正在生成工作流...' : '给千智发送消息，描述你要自动化的业务流程'}
          rows={3}
          value={workflowPrompt}
          disabled={generating}
        />
        <div>
          <button type="button" disabled={generating}><Plus size={17} /></button>
          <button type="button" disabled={generating}><Upload size={17} /></button>
          <button type="button" disabled={generating}>/</button>
          <button type="button" disabled={generating}><Mic size={17} /></button>
          <button className={`sendButton ${generating ? 'sendButtonLoading' : ''}`} disabled={generating} type="submit">
            {generating ? <Activity className="spin" size={17} /> : <Send size={17} />}
          </button>
        </div>
      </form>
    </div>
  )
}
