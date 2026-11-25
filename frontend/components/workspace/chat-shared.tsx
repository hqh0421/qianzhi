'use client'

import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowUp,
  Bot,
  Brain,
  BookOpen,
  Check,
  Copy,
  Cpu,
  Dot,
  ChevronDown,
  ChevronRight,
  Download,
  ExternalLink,
  FileText,
  Link,
  Loader2,
  Maximize2,
  Minimize2,
  Pencil,
  RotateCcw,
  Share2,
  ThumbsDown,
  ThumbsUp,
  Volume2,
  Sparkles,
  Table2,
  Workflow,
  Wrench,
  X,
} from 'lucide-react'
import { MarkdownRenderer } from '@/components/ui/markdown'
import { WebToolStatus } from '@/components/workspace/web-tool-status'
import type { UploadedFile } from '@/hooks/use-file-upload'
import type { WorkflowCopilotToolCall, WorkflowDiff } from '@/lib/workflows'
import type { GenerationActivity, GenerationStep, Message } from '@/stores/conversation'

const ACTIVITY_ICONS: Record<GenerationActivity['kind'], typeof Sparkles> = {
  start: Sparkles,
  info: Dot,
  analysis: Cpu,
  success: Check,
  error: AlertTriangle,
  heartbeat: Activity,
  subagent: Bot,
  tool: Wrench,
}

const TOOL_LABELS: Record<string, string> = {
  workflow: '工作流智能体',
  knowledge: '知识库智能体',
  research: '联网研究智能体',
  rpa: 'RPA 智能体',
  run_browser_task: '执行浏览器任务',
  cancel_browser_task: '取消浏览器任务',
  list_workflows: '列出工作流',
  edit_workflow: '编辑工作流',
  run_workflow: '运行工作流',
  get_workflow: '读取工作流',
  list_nodes: '查看当前节点',
  search_nodes: '查找相关节点',
  get_workflow_run_options: '获取运行入口',
  get_node_upstream_references: '获取上游引用',
  table: '数据表操作',
  file_write: '写入文件',
  file_append: '追加文件内容',
  file_fetch: '获取外部文件',
  file_compress: '压缩文件',
  file_decompress: '解压文件',
  file_manage_sharing: '管理文件共享',
  file_rename: '重命名文件',
  file_delete: '删除文件',
  file_move: '移动文件',
  file_create_folder: '创建文件夹',
  file_patch: '修改文件',
  create_workspace_skill: '创建工作区技能',
  run_user_skill: '运行用户技能',
}

function looksLikeRawJson(content: string) {
  const value = content.trim()
  return value.startsWith('{') || value.startsWith('```json') || value.includes('"action"') || value.includes('"params"')
}

export function toolLabel(name: string) {
  return TOOL_LABELS[name] || name
}

function toolTarget(call: WorkflowCopilotToolCall) {
  const args = call.arguments || {}
  const title = args.title || args.nodeTitle || args.nodeType || args.nodeId || args.query
  return typeof title === 'string' && title ? title : ''
}

function browserResultData(call: WorkflowCopilotToolCall): Record<string, unknown> | null {
  const pending: WorkflowCopilotToolCall[] = [call]
  const visited = new Set<WorkflowCopilotToolCall>()

  while (pending.length > 0) {
    const current = pending.shift()
    if (!current || visited.has(current)) continue
    visited.add(current)
    const data = current.result?.data
    if (!data || typeof data !== 'object') continue
    const record = data as Record<string, unknown>
    if (record.hostedBrowser && typeof record.hostedBrowser === 'object') return record
    if (Array.isArray(record.toolCalls)) {
      for (const nested of record.toolCalls) {
        if (nested && typeof nested === 'object') pending.push(nested as WorkflowCopilotToolCall)
      }
    }
  }
  return null
}

function toolStatus(call: WorkflowCopilotToolCall) {
  const resultData = browserResultData(call) || call.result?.data
  if (
    resultData &&
    typeof resultData === 'object' &&
    (resultData as Record<string, unknown>).status === 'waiting_login'
  ) {
    return '需要你登录网站，RPA 已安全暂停'
  }
  if (
    call.result?.ok === false &&
    resultData &&
    typeof resultData === 'object' &&
    (resultData as Record<string, unknown>).recoverable === true
  ) {
    return call.result.summary || '该来源暂时无法访问，已跳过'
  }
  if (call.result?.errors?.length) return call.result.errors[0]
  if (call.result?.summary) return call.result.summary
  if (call.result?.ok === false) return '执行失败'
  return '已完成'
}

function diffLines(diff?: WorkflowDiff) {
  if (!diff) return []
  const lines: string[] = []
  const added = diff.addedNodes || []
  const updated = diff.updatedNodes || []
  const removed = diff.removedNodeIds || []
  const addedEdges = diff.addedEdges || []

  if (added.length) lines.push(`新增 ${added.length} 个节点：${added.map((node) => node.title).join('、')}`)
  if (updated.length) lines.push(`更新 ${updated.length} 个节点：${updated.map((item) => item.after.title).join('、')}`)
  if (removed.length) lines.push(`删除 ${removed.length} 个节点`)
  if (addedEdges.length) lines.push(`新增 ${addedEdges.length} 条连线`)
  return lines
}

function buildAssistantSummary(message: Message) {
  const lines = diffLines(message.workflowDiff)
  if (lines.length > 0) return `已完成这次工作流调整：${lines.join('；')}。`
  if (message.toolCalls?.length) return '已完成这次工作流检查，下面是执行过程。'
  return message.content
}

export type Citation = {
  type?: string
  title?: string
  url?: string | null
  documentId?: string | null
  documentName?: string | null
  snippet?: string
  score?: number | null
  toolName?: string
  sourceIndex?: number
}

function getMessageCitations(message: Message): Citation[] {
  const value = message.metadata?.citations
  return Array.isArray(value) ? value.filter((item): item is Citation => Boolean(item && typeof item === 'object')) : []
}

function getMessageActivities(message: Message): GenerationActivity[] {
  const value = message.metadata?.generationActivities
  if (!Array.isArray(value)) return []
  return value.filter((item): item is GenerationActivity => {
    if (!item || typeof item !== 'object') return false
    const activity = item as Partial<GenerationActivity>
    return (
      typeof activity.id === 'string' &&
      typeof activity.title === 'string' &&
      typeof activity.detail === 'string' &&
      typeof activity.kind === 'string' &&
      typeof activity.timestamp === 'number'
    )
  })
}

function getMessageSteps(message: Message): GenerationStep[] {
  const value = message.metadata?.generationSteps
  if (!Array.isArray(value)) return []
  return value.filter((item): item is GenerationStep => {
    if (!item || typeof item !== 'object') return false
    const step = item as Partial<GenerationStep>
    return (
      typeof step.stepId === 'string' &&
      typeof step.label === 'string' &&
      typeof step.description === 'string' &&
      typeof step.status === 'string'
    )
  })
}

type SkillArtifact = {
  fileId: string
  name: string
  size: number
  mimeType: string
}

function getSkillArtifacts(toolCalls: WorkflowCopilotToolCall[]): SkillArtifact[] {
  const artifacts: SkillArtifact[] = []
  const pending = [...toolCalls]
  const visited = new Set<WorkflowCopilotToolCall>()

  while (pending.length > 0 && artifacts.length < 50) {
    const call = pending.shift()
    if (!call || visited.has(call)) continue
    visited.add(call)

    const data = call.result?.data
    if (call.name === 'run_user_skill' && data && Array.isArray(data.artifacts)) {
      for (const item of data.artifacts) {
        if (!item || typeof item !== 'object') continue
        const artifact = item as Record<string, unknown>
        if (typeof artifact.fileId !== 'string' || typeof artifact.name !== 'string') continue
        artifacts.push({
          fileId: artifact.fileId,
          name: artifact.name,
          size: typeof artifact.size === 'number' ? artifact.size : 0,
          mimeType: typeof artifact.mimeType === 'string' ? artifact.mimeType : '',
        })
        if (artifacts.length >= 50) break
      }
    }

    if (data && Array.isArray(data.toolCalls)) {
      for (const nested of data.toolCalls) {
        if (nested && typeof nested === 'object') pending.push(nested as WorkflowCopilotToolCall)
      }
    }
  }

  return artifacts
}

function formatArtifactSize(size: number) {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

function SkillArtifactPanel({ artifacts }: { artifacts: SkillArtifact[] }) {
  if (!artifacts.length) return null
  return (
    <div className="skillArtifactPanel">
      <div className="skillArtifactHeading">Skill 生成的文件</div>
      <div className="skillArtifactList">
        {artifacts.map((artifact) => (
          <a
            className="skillArtifactItem"
            href={`/api/v1/files/workspace/${encodeURIComponent(artifact.fileId)}/download`}
            key={artifact.fileId}
          >
            <span className="skillArtifactIcon"><FileText size={17} /></span>
            <span className="skillArtifactBody">
              <span className="skillArtifactName" title={artifact.name}>{artifact.name}</span>
              <span className="skillArtifactMeta">
                {formatArtifactSize(artifact.size)}
                {artifact.mimeType ? ` · ${artifact.mimeType}` : ''}
              </span>
            </span>
            <Download size={16} />
          </a>
        ))}
      </div>
    </div>
  )
}

function citationLabel(type?: string) {
  if (type === 'web') return '网页'
  if (type === 'knowledgebase') return '知识库'
  if (type === 'table') return '数据表'
  if (type === 'file') return '文件'
  return '来源'
}

function citationIcon(type?: string) {
  if (type === 'knowledgebase') return BookOpen
  if (type === 'table') return Table2
  if (type === 'file') return FileText
  return Link
}

export function CitationDrawer({ citations, onClose }: { citations: Citation[]; onClose: () => void }) {
  return (
    <aside className="citationDrawer" aria-label="参考资料">
      <div className="citationDrawerHeader">
        <h2>参考资料（{citations.length}）</h2>
        <button type="button" className="citationDrawerClose" onClick={onClose} title="关闭">
          <X size={17} />
        </button>
      </div>
      <div className="citationDrawerList">
        {citations.map((citation, index) => {
          const Icon = citationIcon(citation.type)
          const title = citation.title || citation.documentName || citation.url || `来源 ${index + 1}`
          const isWebUrl = citation.url && /^https?:\/\//i.test(citation.url)
          return (
            <div className="citationDrawerItem" key={`${citation.type || 'source'}-${citation.url || citation.documentId || 'unknown'}-${index}`}>
              <div className="citationDrawerItemHeader">
                <span className="citationDrawerSource">
                  <Icon size={13} />
                  <span>{citation.documentName || citationLabel(citation.type)}</span>
                </span>
                <span className="citationDrawerIndex">{citation.sourceIndex || index + 1}</span>
              </div>
              {isWebUrl ? (
                <a className="citationDrawerTitle" href={citation.url || ''} target="_blank" rel="noreferrer">
                  {title}
                  <ExternalLink size={12} />
                </a>
              ) : (
                <div className="citationDrawerTitle">{title}</div>
              )}
              {citation.snippet ? <div className="citationDrawerSnippet">{citation.snippet}</div> : null}
              {typeof citation.score === 'number' ? <div className="citationDrawerMeta">相关度 {citation.score.toFixed(2)}</div> : null}
            </div>
          )
        })}
      </div>
    </aside>
  )
}

function CitationPanel({ citations, onOpen }: { citations: Citation[]; onOpen?: (citations: Citation[]) => void }) {
  if (!citations.length) return null
  return (
    <div className="messageCitations">
      <button type="button" className="citationReferencePill" onClick={() => onOpen?.(citations)}>
        <span>参考{citations.length}条资料</span>
        <span className="citationReferenceArrow"><ChevronRight size={13} /></span>
      </button>
    </div>
  )
}
function AssistantMessageActions({ content, onRetry }: { content: string; onRetry?: () => void }) {
  const [copied, setCopied] = useState(false)
  const [feedback, setFeedback] = useState<'up' | 'down' | null>(null)
  const [speaking, setSpeaking] = useState(false)

  useEffect(() => () => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) window.speechSynthesis.cancel()
  }, [])

  function handleCopy() {
    navigator.clipboard.writeText(content).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    })
  }

  function handleSpeak() {
    if (!('speechSynthesis' in window)) return
    if (speaking) {
      window.speechSynthesis.cancel()
      setSpeaking(false)
      return
    }
    const utterance = new SpeechSynthesisUtterance(content)
    utterance.lang = 'zh-CN'
    utterance.onend = () => setSpeaking(false)
    utterance.onerror = () => setSpeaking(false)
    window.speechSynthesis.speak(utterance)
    setSpeaking(true)
  }

  async function handleShare() {
    if (navigator.share) {
      await navigator.share({ text: content }).catch(() => undefined)
      return
    }
    await navigator.clipboard.writeText(content)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div className="chatAssistantActions">
      <div className="chatAssistantActionGroup">
        <button className="chatAssistantActionBtn" onClick={handleCopy} title="复制" type="button">
          {copied ? <Check size={18} /> : <Copy size={18} />}
        </button>
        {onRetry ? (
          <button className="chatAssistantActionBtn" onClick={onRetry} title="重新生成" type="button">
            <RotateCcw size={18} />
          </button>
        ) : null}
        <button className={`chatAssistantActionBtn${speaking ? ' active' : ''}`} onClick={handleSpeak} title={speaking ? '停止朗读' : '朗读'} type="button">
          <Volume2 size={19} />
        </button>
        <button
          aria-pressed={feedback === 'up'}
          className={`chatAssistantActionBtn${feedback === 'up' ? ' active' : ''}`}
          onClick={() => setFeedback((value) => value === 'up' ? null : 'up')}
          title="有帮助"
          type="button"
        >
          <ThumbsUp size={18} />
        </button>
        <button
          aria-pressed={feedback === 'down'}
          className={`chatAssistantActionBtn${feedback === 'down' ? ' active' : ''}`}
          onClick={() => setFeedback((value) => value === 'down' ? null : 'down')}
          title="没有帮助"
          type="button"
        >
          <ThumbsDown size={18} />
        </button>
        <button className="chatAssistantActionBtn" onClick={() => void handleShare()} title="分享" type="button">
          <Share2 size={19} />
        </button>
      </div>
    </div>
  )
}function formatToolDuration(totalMs: number) {
  if (totalMs < 1000) return `${Math.max(1, Math.round(totalMs))}ms`
  return `${(totalMs / 1000).toFixed(1)}s`
}

function toolCallNeedsBrowser(call: WorkflowCopilotToolCall) {
  const data = browserResultData(call) || call.result?.data
  const status = data && typeof data.status === 'string' ? data.status : ''
  return status === 'waiting_login'
}

/**
 * 工具过程折叠台账（模块 20 FR-2）：连续同类调用合并一行（×计数+总时长+状态字形），
 * 默认收起、点开看每次调用详情；失败组与等待登录组例外常显（失败不折叠）。
 */
function ToolLedger({
  toolCalls,
  durations,
}: {
  toolCalls: WorkflowCopilotToolCall[]
  durations?: Record<string, { totalMs: number; count: number }>
}) {
  if (!toolCalls.length) return null
  const groups: { name: string; calls: WorkflowCopilotToolCall[] }[] = []
  for (const call of toolCalls) {
    const last = groups[groups.length - 1]
    if (last && last.name === call.name) last.calls.push(call)
    else groups.push({ name: call.name, calls: [call] })
  }
  return (
    <div className="toolLedger">
      {groups.map((group, index) => (
        <ToolLedgerRow
          key={`${group.name}-${index}`}
          group={group}
          duration={durations?.[group.name]}
        />
      ))}
    </div>
  )
}

function ToolLedgerRow({
  group,
  duration,
}: {
  group: { name: string; calls: WorkflowCopilotToolCall[] }
  duration?: { totalMs: number; count: number }
}) {
  const failedCount = group.calls.filter((call) => call.result?.ok === false).length
  const waitingBrowser = group.calls.some((call) => toolCallNeedsBrowser(call))
  // 失败不折叠；托管浏览器等待登录强制展开
  const [open, setOpen] = useState(failedCount > 0 || waitingBrowser)
  const countLabel = group.calls.length > 1 ? ` ×${group.calls.length}` : ''
  const hasDuration = typeof duration?.totalMs === 'number' && duration.totalMs > 0
  return (
    <div className={`toolLedgerRow ${failedCount > 0 ? 'hasFailure' : ''}`}>
      <button
        type="button"
        className="toolLedgerHeader"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        <span className={`toolLedgerGlyph ${failedCount > 0 ? 'failed' : 'ok'}`}>
          {failedCount > 0 ? <AlertTriangle size={13} /> : <Check size={13} />}
        </span>
        <strong>{toolLabel(group.name)}</strong>
        {countLabel ? <span className="toolLedgerCount">{countLabel}</span> : null}
        {hasDuration ? (
          <span className="toolLedgerDuration">{formatToolDuration(duration!.totalMs)}</span>
        ) : null}
        <span className="toolLedgerChevron">{open ? <ChevronDown size={13} /> : <ChevronRight size={13} />}</span>
      </button>
      {open ? (
        <div className="toolLedgerDetails">
          {group.calls.map((call, index) => (
            <ToolLedgerDetail
              key={`${group.name}-${index}`}
              call={call}
              index={index + 1}
              total={group.calls.length}
            />
          ))}
        </div>
      ) : null}
    </div>
  )
}

function ToolLedgerDetail({
  call,
  index,
  total,
}: {
  call: WorkflowCopilotToolCall
  index: number
  total: number
}) {
  // RPA 的实际工具结果嵌套在专业子智能体 data.toolCalls 中。
  const data = browserResultData(call) || call.result?.data
  const hostedBrowser = data && typeof data.hostedBrowser === 'object'
    ? data.hostedBrowser as Record<string, unknown>
    : null
  const liveViewUrl = typeof hostedBrowser?.liveViewUrl === 'string' ? hostedBrowser.liveViewUrl : ''
  const browserSessionId = typeof data?.browserSessionId === 'string' ? data.browserSessionId : ''
  const browserStatus = data && typeof data.status === 'string' ? data.status : ''
  const browserSteps = data && Array.isArray(data.steps)
    ? data.steps.filter((step): step is Record<string, unknown> => Boolean(step) && typeof step === 'object')
    : []
  const countSuffix = total > 1 ? ` #${index}` : ''
  return (
    <div className={`copilotToolStep ${call.result?.ok === false ? 'toolStepError' : ''}`}>
      <span className="toolStepIndex">{index}</span>
      <div className="toolStepBody">
        <strong>{toolLabel(call.name)}{countSuffix}</strong>
        <ToolStepStatusText text={[toolTarget(call), toolStatus(call)].filter(Boolean).join(' · ')} />
        <WebToolStatus call={call} />
        {browserSteps.length ? (
          <div className="browserTaskSteps" aria-label="浏览器执行步骤">
            {browserSteps.map((step, stepIndex) => (
              <span className={step.ok === false ? 'failed' : 'completed'} key={`${String(step.action || 'step')}-${stepIndex}`}>
                {step.ok === false ? '失败' : '完成'} · {String(step.action || '浏览器动作')}
                {typeof step.durationMs === 'number' ? ` · ${step.durationMs}ms` : ''}
              </span>
            ))}
          </div>
        ) : null}
        {liveViewUrl ? (
          <HostedBrowserView
            liveViewUrl={liveViewUrl}
            sessionId={browserSessionId}
            status={browserStatus}
          />
        ) : null}
      </div>
    </div>
  )
}

function getMessageToolDurations(message: Message): Record<string, { totalMs: number; count: number }> | undefined {
  const value = message.metadata?.toolDurations
  if (value && typeof value === 'object') return value as Record<string, { totalMs: number; count: number }>
  return undefined
}

function HostedBrowserView({ liveViewUrl, sessionId, status }: { liveViewUrl: string; sessionId: string; status: string }) {
  const [open, setOpen] = useState(status === 'waiting_login')
  const [fullscreen, setFullscreen] = useState(false)

  useEffect(() => {
    if (status === 'waiting_login') setOpen(true)
  }, [status, liveViewUrl])

  useEffect(() => {
    if (!open) setFullscreen(false)
  }, [open])

  useEffect(() => {
    if (!open) return
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      if (fullscreen) setFullscreen(false)
      else setOpen(false)
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [fullscreen, open])

  function resumeAgent() {
    setOpen(false)
    window.dispatchEvent(new CustomEvent('qianzhi:rpa-resume', { detail: { sessionId } }))
  }

  return (
    <>
      <div className="hostedBrowserLoginPanel">
        <div>
          <strong>{status === 'waiting_login' ? '浏览器等待你完成登录' : '云端浏览器会话进行中'}</strong>
          <span>登录信息仅保留在隔离浏览器中，会话结束后自动回收</span>
        </div>
        <button onClick={() => setOpen(true)} type="button">在侧边栏操作</button>
      </div>
      {open ? (
        <aside
          aria-label="千智托管浏览器"
          className={`hostedBrowserDock ${fullscreen ? 'isFullscreen' : ''}`}
        >
          <header>
            <div>
              <strong>千智托管浏览器</strong>
              <span>{status === 'waiting_login' ? '请在下方完成扫码或登录' : '会话进行中'}</span>
            </div>
            <div className="hostedBrowserDockActions">
              <button
                aria-label={fullscreen ? '退出全屏浏览器' : '全屏显示浏览器'}
                aria-pressed={fullscreen}
                onClick={() => setFullscreen((value) => !value)}
                title={fullscreen ? '退出全屏' : '全屏显示'}
                type="button"
              >
                {fullscreen ? <Minimize2 size={17} /> : <Maximize2 size={17} />}
                <span>{fullscreen ? '退出全屏' : '全屏'}</span>
              </button>
              <button aria-label="收起浏览器" onClick={() => setOpen(false)} title="收起" type="button"><X size={18} /></button>
            </div>
          </header>
          <div className="hostedBrowserViewport">
            <iframe
              allow="autoplay; clipboard-read; clipboard-write"
              sandbox="allow-same-origin allow-scripts allow-forms allow-popups allow-popups-to-escape-sandbox"
              src={liveViewUrl}
              title="安全浏览器登录窗口"
            />
          </div>
          <footer>
            <p>请直接在上方完成扫码或登录。密码、验证码和 Cookie 不会发送给智能体。</p>
            <button className="primary" onClick={resumeAgent} type="button">已完成登录，继续执行</button>
          </footer>
        </aside>
      ) : null}
    </>
  )
}

function ActivityFeed({ activities }: { activities: GenerationActivity[] }) {
  if (!activities.length) return null
  const visibleActivities = activities.filter((activity, index) => {
    if (activity.kind !== 'heartbeat' && activity.title !== '持续处理中') return true
    return !activities.slice(index + 1).some((item) => (
      (item.kind === 'heartbeat' || item.title === '持续处理中') &&
      (item.stepId || '') === (activity.stepId || '')
    ))
  })
  return (
    <div className="thinkingActivityList">
      {visibleActivities.slice(-15).map((activity) => {
        const Icon = ACTIVITY_ICONS[activity.kind] || Sparkles
        return (
          <div key={activity.id} className={`thinkingActivityItem kind-${activity.kind}`}>
            <div className="thinkingActivityIcon">
              <Icon size={14} />
            </div>
            <div className="thinkingActivityBody">
              <div className="thinkingActivityTitle">{activity.title}</div>
              <div className="thinkingActivityDetail">{activity.detail}</div>
            </div>
          </div>
        )
      })}
    </div>
  )
}

function CompletedThinkingPanel({ steps, activities }: { steps: GenerationStep[]; activities: GenerationActivity[] }) {
  // 默认收起：用户只需要结论，过程按需展开
  const [expanded, setExpanded] = useState(false)
  if (!activities.length && !steps.length) return null
  const durationMs = activities.length >= 2
    ? Math.max(0, activities[activities.length - 1].timestamp - activities[0].timestamp)
    : 0
  const durationSeconds = Math.max(1, Math.round(durationMs / 1000))
  // FR-3：动作数排除被后续同 step 心跳覆盖的条目（与 ActivityFeed 口径一致）
  const actionCount = activities.filter((activity, index) => {
    if (activity.kind !== 'heartbeat' && activity.title !== '持续处理中') return true
    return !activities.slice(index + 1).some((item) => (
      (item.kind === 'heartbeat' || item.title === '持续处理中') &&
      (item.stepId || '') === (activity.stepId || '')
    ))
  }).length

  return (
    <div className="completedThinkingPanel">
      <div
        className="thinkingToggle completedThinkingToggle"
        onClick={() => setExpanded((value) => !value)}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => { if (e.key === 'Enter') setExpanded((value) => !value) }}
      >
        <div className="thinkingBrain completedThinkingBrain">
          <Brain size={15} />
        </div>
        <div className="thinkingCopy">
          <div className="thinkingTitle completedThinkingTitle">
            <span>已思考</span>
            <span className="thinkingEventCount">用时 {durationSeconds} 秒 · {actionCount} 个动作</span>
          </div>
        </div>
        <div className="thinkingToggleIcon">
          {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </div>
      </div>

      {expanded && (
        <>
          {steps.length > 0 && (
            <div className="generationSteps completedGenerationSteps">
              {steps.map((step) => (
                <div key={step.stepId} className={`generationStep step-${step.status}`}>
                  <div className="stepIndicator">
                    {step.status === 'completed' ? (
                      <Check size={12} />
                    ) : step.status === 'error' ? (
                      <X size={12} />
                    ) : (
                      <span className="stepDot" />
                    )}
                  </div>
                  <div className="stepContent">
                    <span className="stepLabel">{step.label}</span>
                    {step.detail && <span className="stepDetail">{step.detail}</span>}
                    {step.error && <span className="stepError">{step.error}</span>}
                  </div>
                </div>
              ))}
            </div>
          )}
          <div className="thinkingExpanded completedThinkingExpanded">
            <ActivityFeed activities={activities} />
          </div>
        </>
      )}
    </div>
  )
}

/** 工具/子智能体长文本（如研究简报摘要）：超长默认收起，可展开。 */
function ToolStepStatusText({ text }: { text: string }) {
  const [open, setOpen] = useState(false)
  const limit = 160
  if (text.length <= limit) return <span>{text}</span>
  return (
    <span className="toolStepStatusText">
      {open ? text : `${text.slice(0, limit)}…`}
      <button
        type="button"
        className="toolStepStatusToggle"
        onClick={() => setOpen((value) => !value)}
      >
        {open ? '收起' : '展开全文'}
      </button>
    </span>
  )
}

export function AttachedFilesList({
  files,
  onRemove,
}: {
  files: UploadedFile[]
  onRemove: (index: number) => void
}) {
  const [preview, setPreview] = useState<UploadedFile | null>(null)
  if (!files.length) return null
  return (
    <>
    <div className="attachedFilesList">
      {files.map((file, index) => (
        <div key={file.id} className="attachedFile">
          {file.contentType.startsWith('image/') ? (
            <button type="button" className="attachedImageThumb" onClick={() => setPreview(file)} title="点击放大预览">
              <img src={file.previewUrl || file.url} alt={file.name} />
            </button>
          ) : <div className="attachedFileIcon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
              <line x1="16" y1="13" x2="8" y2="13" />
              <line x1="16" y1="17" x2="8" y2="17" />
              <polyline points="10 9 9 9 8 9" />
            </svg>
          </div>}
          <span className="attachedFileName" title={file.name}>{file.name}</span>
          <button type="button" className="attachedFileRemove" onClick={() => onRemove(index)} title="移除">
            <X size={12} />
          </button>
        </div>
      ))}
    </div>
    {preview && (
      <div className="attachedImagePreview" role="dialog" aria-modal="true" onClick={() => setPreview(null)}>
        <button type="button" className="attachedImagePreviewClose" onClick={() => setPreview(null)} title="关闭预览"><X size={20} /></button>
        <img src={preview.previewUrl || preview.url} alt={preview.name} onClick={(event) => event.stopPropagation()} />
      </div>
    )}
    </>
  )
}

function resizeMessageEditor(textarea: HTMLTextAreaElement) {
  const maxHeight = 180
  textarea.style.height = 'auto'
  textarea.style.height = `${Math.min(textarea.scrollHeight, maxHeight)}px`
  textarea.style.overflowY = textarea.scrollHeight > maxHeight ? 'auto' : 'hidden'
}

export function BasicMessageBubble({
  message,
  onEdit,
  liveGeneration,
  reasoningText,
  approvalContent,
  onOpenCitations,
  onRetry,
}: {
  message: Message
  onEdit?: (messageId: string, content: string) => boolean | void | Promise<boolean | void>
  liveGeneration?: {
    steps: GenerationStep[]
    activities: GenerationActivity[]
    defaultExpanded?: boolean
  }
  /** 生成中的模型思考原文（reasoning_content），只在最后一条助手消息上透传 */
  reasoningText?: string
  approvalContent?: ReactNode
  onOpenCitations?: (citations: Citation[]) => void
  onRetry?: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [editContent, setEditContent] = useState(message.content)
  const [savingEdit, setSavingEdit] = useState(false)
  const editRef = useRef<HTMLTextAreaElement>(null)
  const isUser = message.role === 'user'
  const citations = getMessageCitations(message)
  const activities = getMessageActivities(message)
  const completedSteps = getMessageSteps(message)
  const skillArtifacts = getSkillArtifacts(message.toolCalls || [])
  const selectedSkill =
    typeof message.metadata?.selectedSkill === 'string' ? message.metadata.selectedSkill : null

  useEffect(() => {
    if (!editing) return
    const textarea = editRef.current
    if (!textarea) return
    textarea.focus()
    textarea.setSelectionRange(textarea.value.length, textarea.value.length)
    resizeMessageEditor(textarea)
  }, [editing])

  async function submitEdit() {
    const content = editContent.trim()
    if (!onEdit || !content || savingEdit) return
    setSavingEdit(true)
    try {
      const result = await onEdit(message.id, content)
      if (result !== false) setEditing(false)
    } finally {
      setSavingEdit(false)
    }
  }

  return (
    <div className={`chatMessage ${isUser ? 'chatMessageUser' : 'chatMessageAssistant'}`}>
      {isUser ? (
        <div className="chatMessageUserWrap">
          {editing ? (
            <div className="chatMessageInlineEditor">
              <textarea
                aria-label="编辑已发送消息"
                disabled={savingEdit}
                onChange={(event) => {
                  setEditContent(event.target.value)
                  resizeMessageEditor(event.currentTarget)
                }}
                onKeyDown={(event) => {
                  if (event.key === 'Escape') {
                    setEditContent(message.content)
                    setEditing(false)
                  }
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault()
                    void submitEdit()
                  }
                }}
                ref={editRef}
                rows={1}
                value={editContent}
              />
              <div className="chatMessageInlineEditorActions">
                <button
                  aria-label="取消编辑"
                  className="chatMessageInlineCancel"
                  disabled={savingEdit}
                  onClick={() => {
                    setEditContent(message.content)
                    setEditing(false)
                  }}
                  title="取消"
                  type="button"
                >
                  <X size={15} />
                </button>
                <button
                  aria-label="发送编辑后的消息"
                  className="chatMessageInlineSend"
                  disabled={savingEdit || !editContent.trim()}
                  onClick={() => void submitEdit()}
                  title="发送"
                  type="button"
                >
                  {savingEdit ? <Loader2 className="spin" size={15} /> : <ArrowUp size={15} strokeWidth={2.5} />}
                </button>
              </div>
            </div>
          ) : (
            <>
              <div className="chatMessageUserBubble">{message.content}</div>
              <UserMessageActions
                content={message.content}
                onEdit={onEdit ? () => {
                  setEditContent(message.content)
                  setEditing(true)
                } : undefined}
              />
            </>
          )}
        </div>
      ) : (
        <div className="chatMessageAssistantText">
          {liveGeneration ? (
            <GenerationThinkingPanel
              steps={liveGeneration.steps}
              activities={liveGeneration.activities}
              reasoningText={reasoningText}
              defaultExpanded={liveGeneration.defaultExpanded}
            />
          ) : null}
          <CompletedThinkingPanel steps={completedSteps} activities={activities} />
          <ToolLedger toolCalls={message.toolCalls || []} durations={getMessageToolDurations(message)} />
          {selectedSkill ? (
            <div className="selectedSkillBadge">
              <Sparkles size={13} />
              已使用 Skill：{selectedSkill}
            </div>
          ) : null}
          <MarkdownRenderer content={message.content} />
          <SkillArtifactPanel artifacts={skillArtifacts} />
          {approvalContent}
          <CitationPanel citations={citations} onOpen={onOpenCitations} />
          {!liveGeneration && message.content.trim() ? (
            <AssistantMessageActions content={message.content} onRetry={onRetry} />
          ) : null}
        </div>
      )}
    </div>
  )
}

export function UserMessageActions({ content, onEdit }: { content: string; onEdit?: () => void }) {
  const [copied, setCopied] = useState(false)

  function handleCopy() {
    navigator.clipboard.writeText(content).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    })
  }

  return (
    <div className="chatMessageActions">
      <button type="button" className="chatMessageActionBtn" title="复制" onClick={handleCopy}>
        {copied ? <Check size={12} /> : <Copy size={12} />}
      </button>
      {onEdit ? (
        <button type="button" className="chatMessageActionBtn" title="编辑" onClick={onEdit}>
          <Pencil size={12} />
        </button>
      ) : null}
    </div>
  )
}

export function WorkflowMessageBubble({
  liveGeneration,
  message,
  onEdit,
}: {
  liveGeneration?: {
    steps: GenerationStep[]
    activities: GenerationActivity[]
  }
  message: Message
  onEdit?: (messageId: string) => void
}) {
  const isUser = message.role === 'user'
  const toolCalls = message.toolCalls || []
  const lines = diffLines(message.workflowDiff)
  const shouldHideRawContent = !isUser && toolCalls.length > 0 && looksLikeRawJson(message.content)
  const assistantContent = shouldHideRawContent ? buildAssistantSummary(message) : message.content
  const activities = getMessageActivities(message)
  const completedSteps = getMessageSteps(message)

  return (
    <div className={`messageBubble ${isUser ? 'messageUser' : 'messageAssistant'}`}>
      {isUser ? (
        <div className="messageUserWrap">
          <div className="messageUserBubble">{message.content}</div>
          <UserMessageActions content={message.content} onEdit={onEdit ? () => onEdit(message.id) : undefined} />
        </div>
      ) : (
        <div className="messageAssistantText">
          {liveGeneration ? (
            <div className="workflowLiveProcess" data-workflow-live-process>
              <GenerationThinkingPanel steps={liveGeneration.steps} activities={liveGeneration.activities} />
            </div>
          ) : null}
          <CompletedThinkingPanel steps={completedSteps} activities={activities} />
          <ToolLedger toolCalls={toolCalls} durations={getMessageToolDurations(message)} />
          <MarkdownRenderer content={assistantContent} />
          {toolCalls.length > 0 || lines.length > 0 ? (
            <div className="copilotChangeSummary">
              {toolCalls.length > 0 ? (
                <div className="copilotChangeLine">
                  <Check size={13} />
                  调用 {toolCalls.length} 个工作流工具
                </div>
              ) : null}
              {lines.map((line) => (
                <div className="copilotChangeLine" key={line}>
                  <Workflow size={13} />
                  {line}
                </div>
              ))}
            </div>
          ) : null}
        </div>
      )}
    </div>
  )
}

export function LiveGenerationMessage({
  steps,
  activities,
  reasoningText,
  defaultExpanded = false,
}: {
  steps: GenerationStep[]
  activities: GenerationActivity[]
  reasoningText?: string
  defaultExpanded?: boolean
}) {
  return (
    <div className="messageBubble messageAssistant liveGenerationMessage">
      <div className="messageAssistantText">
        <GenerationThinkingPanel
          steps={steps}
          activities={activities}
          reasoningText={reasoningText}
          defaultExpanded={defaultExpanded}
        />
      </div>
    </div>
  )
}

function GenerationThinkingPanel({
  steps,
  activities,
  reasoningText,
  defaultExpanded = false,
}: {
  steps: GenerationStep[]
  activities: GenerationActivity[]
  reasoningText?: string
  defaultExpanded?: boolean
}) {
  const [expanded, setExpanded] = useState(defaultExpanded)
  const latestActivity = activities[activities.length - 1]
  const currentLabel = latestActivity?.title || '正在思考'
  const currentDetail = latestActivity?.detail || '正在启动 Agent...'
  const visibleActivities = activities.slice(-8)

  const runningStep = steps.find((s) => s.status === 'running')
  const completedCount = steps.filter((s) => s.status === 'completed').length
  const hasSteps = steps.length > 0

  return (
    <div className="liveGenerationMessage">
        <div
          className="thinkingToggle"
          onClick={() => setExpanded((v) => !v)}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => { if (e.key === 'Enter') setExpanded((v) => !v) }}
        >
          <div className="thinkingBrain">
            <Brain size={15} />
          </div>
          <div className="thinkingCopy">
            <div className="thinkingTitle">
              <span>正在生成</span>
              <Loader2 className="spin" size={12} />
              {hasSteps && (
                <span className="thinkingEventCount">
                  {completedCount}/{steps.length}
                </span>
              )}
            </div>
            {hasSteps && runningStep ? (
              <div className="thinkingDetail" title={runningStep.detail || runningStep.description}>
                <span className="thinkingDetailLabel">{runningStep.label}</span>
                {runningStep.detail && <span className="thinkingDetailSep">·</span>}
                <span className="thinkingDetailText">{runningStep.detail || runningStep.description}</span>
              </div>
            ) : (
              <div className="thinkingDetail" title={[currentLabel, currentDetail].filter(Boolean).join(' · ')}>
                <span className="thinkingDetailLabel">{currentLabel}</span>
                {currentDetail && <span className="thinkingDetailSep">·</span>}
                <span className="thinkingDetailText">{currentDetail}</span>
              </div>
            )}
          </div>
          <div className="thinkingToggleIcon">
            {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </div>
        </div>

        {hasSteps && (
          <div className="generationSteps">
            {steps.map((step) => (
              <div key={step.stepId} className={`generationStep step-${step.status}`}>
                <div className="stepIndicator">
                  {step.status === 'completed' ? (
                    <Check size={12} />
                  ) : step.status === 'running' ? (
                    <Loader2 size={12} className="spin" />
                  ) : step.status === 'error' ? (
                    <X size={12} />
                  ) : (
                    <span className="stepDot" />
                  )}
                </div>
                <div className="stepContent">
                  <span className="stepLabel">{step.label}</span>
                  {step.detail && <span className="stepDetail">{step.detail}</span>}
                  {step.error && <span className="stepError">{step.error}</span>}
                </div>
              </div>
            ))}
          </div>
        )}

        {expanded && (
          <div className="thinkingExpanded">
            {reasoningText ? (
              <div className="reasoningDraftBlock" aria-label="模型思考过程">
                {reasoningText}
              </div>
            ) : null}
            <ActivityFeed activities={visibleActivities} />
          </div>
        )}
    </div>
  )
}
