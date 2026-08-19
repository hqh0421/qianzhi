'use client'

import Link from 'next/link'
import { useEffect, useMemo, useState } from 'react'
import {
  ArrowLeft,
  Bot,
  Braces,
  CheckCircle2,
  ChevronRight,
  Clock3,
  ExternalLink,
  LoaderCircle,
  Power,
  Search,
  SlidersHorizontal,
  Workflow,
  X,
} from 'lucide-react'

import { ToastContainer } from '@/components/ui/toast-container'
import { apiGet, apiPatch } from '@/lib/api'
import { useToastStore } from '@/stores/toast'
import { WorkflowApiGuide } from './workflow-api-guide'
import { WorkflowScheduleManager } from './workflow-schedule-manager'
import './page.css'

type WorkflowAppRevision = {
  id: string
  version: number
  active: boolean
  publishedAt: string
  inputSchema?: Record<string, unknown>
  outputSchema?: Record<string, unknown>
}

type WorkflowApp = {
  id: string
  sourceWorkflowId: string
  toolKey: string
  registryName: string
  displayName: string
  description: string
  enabled: boolean
  toolEnabled: boolean
  assistantEnabled: boolean
  apiEnabled: boolean
  assistantWelcomeMessage: string
  draftChanged: boolean
  activeRevisionId: string | null
  revisions: WorkflowAppRevision[]
  createdAt: string
  updatedAt: string
}

type AppFilter = 'all' | 'enabled' | 'disabled'
type SurfaceField = 'toolEnabled' | 'assistantEnabled' | 'apiEnabled'

const surfaceLabels: Record<SurfaceField, { title: string; description: string; icon: typeof Bot }> = {
  toolEnabled: {
    title: '智能体工具',
    description: '允许获得授权的智能体按输入契约调用。',
    icon: Bot,
  },
  assistantEnabled: {
    title: '流程助手',
    description: '面向用户的固定流程入口，不经过智能体自主规划。',
    icon: Workflow,
  },
  apiEnabled: {
    title: 'External API',
    description: '允许持有服务 API Key 的外部系统调用。',
    icon: Braces,
  },
}

function activeRevision(app: WorkflowApp) {
  return app.revisions.find((revision) => revision.active)
}

function enabledSurfaceCount(app: WorkflowApp) {
  return Number(app.toolEnabled) + Number(app.assistantEnabled) + Number(app.apiEnabled)
}

function formatDate(value: string) {
  if (!value) return '暂无记录'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

export default function WorkflowAppsPage() {
  const [apps, setApps] = useState<WorkflowApp[]>([])
  const [selected, setSelected] = useState<WorkflowApp | null>(null)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState<AppFilter>('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [pendingField, setPendingField] = useState<string | null>(null)
  const [apiConfigOpen, setApiConfigOpen] = useState(false)

  async function loadApps() {
    setLoading(true)
    setError('')
    try {
      const response = await apiGet<{ tools: WorkflowApp[] }>('/workflows/tool-publications')
      setApps(response.tools || [])
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '流程应用加载失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadApps()
  }, [])

  const filteredApps = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    return apps.filter((app) => {
      if (filter === 'enabled' && !app.enabled) return false
      if (filter === 'disabled' && app.enabled) return false
      if (!normalized) return true
      return [app.displayName, app.description, app.toolKey]
        .some((value) => value.toLowerCase().includes(normalized))
    })
  }, [apps, filter, query])

  function replaceApp(updated: WorkflowApp) {
    setApps((current) => current.map((item) => item.id === updated.id ? updated : item))
    setSelected((current) => current?.id === updated.id ? updated : current)
  }

  async function toggleApp(app: WorkflowApp) {
    setPendingField('enabled')
    try {
      const updated = await apiPatch<WorkflowApp>(
        `/workflows/${app.sourceWorkflowId}/tool-publications`,
        { enabled: !app.enabled },
      )
      replaceApp(updated)
      useToastStore.getState().addToast('success', updated.enabled ? '流程应用已启用' : '流程应用已停用')
    } catch (reason) {
      useToastStore.getState().addToast('error', reason instanceof Error ? reason.message : '状态更新失败')
    } finally {
      setPendingField(null)
    }
  }

  async function toggleSurface(app: WorkflowApp, field: SurfaceField) {
    setPendingField(field)
    try {
      const requestField = field === 'toolEnabled'
        ? 'toolEnabled'
        : field === 'assistantEnabled'
          ? 'assistantEnabled'
          : 'apiEnabled'
      const updated = await apiPatch<WorkflowApp>(
        `/workflows/${app.sourceWorkflowId}/tool-publications/surfaces`,
        { [requestField]: !app[field] },
      )
      replaceApp(updated)
      if (field === 'apiEnabled' && !updated.apiEnabled) setApiConfigOpen(false)
      useToastStore.getState().addToast('success', `${surfaceLabels[field].title}${updated[field] ? '已开启' : '已关闭'}`)
    } catch (reason) {
      useToastStore.getState().addToast('error', reason instanceof Error ? reason.message : '入口状态更新失败')
    } finally {
      setPendingField(null)
    }
  }

  function prepareCanvasOpen(app: WorkflowApp) {
    localStorage.setItem('qianzhi_workflowId', app.sourceWorkflowId)
    localStorage.setItem('qianzhi_activeModule', 'workflow')
  }

  function canvasHref(app: WorkflowApp) {
    return `/?module=workflow&workflowId=${encodeURIComponent(app.sourceWorkflowId)}`
  }

  const enabledCount = apps.filter((app) => app.enabled).length
  const assistantCount = apps.filter((app) => app.enabled && app.assistantEnabled).length
  const apiCount = apps.filter((app) => app.enabled && app.apiEnabled).length

  return (
    <main className="workflowAppsRoutePage">
      <div className="workflowAppsShell">
        <nav className="workflowAppsBreadcrumb" aria-label="面包屑导航">
          <Link href="/"><ArrowLeft size={14} />工作区</Link>
          <span>/</span>
          <span className="current">流程应用</span>
        </nav>

        <header className="workflowAppsHeader">
          <div>
            <p className="workflowAppsEyebrow">WORKFLOW APPS</p>
            <h1>流程应用</h1>
            <p>集中管理已发布工作流，以及智能体工具、流程助手和外部 API 三种调用入口。</p>
          </div>
          <Link className="workflowAppsPrimaryAction" href="/" onClick={() => localStorage.setItem('qianzhi_activeModule', 'workflow')}>
            <Workflow size={17} />进入工作流列表
          </Link>
        </header>

        <section className="workflowAppsStats" aria-label="流程应用概览">
          <span><b>{apps.length}</b>已发布</span>
          <span><b>{enabledCount}</b>运行中</span>
          <span><b>{assistantCount}</b>流程助手</span>
          <span><b>{apiCount}</b>API 已开放</span>
        </section>

        <section className="workflowAppsContent">
          <div className="workflowAppsToolbar">
            <label className="workflowAppsSearch">
              <Search size={17} />
              <input aria-label="搜索流程应用" onChange={(event) => setQuery(event.target.value)} placeholder="搜索名称、描述或应用标识" value={query} />
            </label>
            <div className="workflowAppsFilters" role="tablist" aria-label="流程应用筛选">
              <button aria-selected={filter === 'all'} className={filter === 'all' ? 'active' : ''} onClick={() => setFilter('all')} role="tab" type="button">全部</button>
              <button aria-selected={filter === 'enabled'} className={filter === 'enabled' ? 'active' : ''} onClick={() => setFilter('enabled')} role="tab" type="button"><CheckCircle2 size={14} />已启用</button>
              <button aria-selected={filter === 'disabled'} className={filter === 'disabled' ? 'active' : ''} onClick={() => setFilter('disabled')} role="tab" type="button"><Power size={14} />已停用</button>
            </div>
          </div>

          {loading ? <div className="workflowAppsFeedback"><LoaderCircle className="spinning" size={20} />正在加载已发布流程应用</div> : null}
          {error ? <div className="workflowAppsFeedback error" role="alert"><p>{error}</p><button onClick={() => void loadApps()} type="button">重试</button></div> : null}
          {!loading && !error && apps.length === 0 ? (
            <div className="workflowAppsEmpty">
              <Workflow size={30} />
              <h2>还没有已发布的流程应用</h2>
              <p>请从工作流列表打开画布，保存并发布后，应用会自动出现在这里。</p>
              <Link href="/" onClick={() => localStorage.setItem('qianzhi_activeModule', 'workflow')}>进入工作流列表</Link>
            </div>
          ) : null}
          {!loading && !error && apps.length > 0 && filteredApps.length === 0 ? (
            <div className="workflowAppsEmpty compact"><Search size={24} /><h2>没有匹配的流程应用</h2><p>调整搜索词或筛选条件后重试。</p></div>
          ) : null}

          {filteredApps.length > 0 ? (
            <div className="workflowAppsGrid">
              {filteredApps.map((app) => {
                const revision = activeRevision(app)
                return (
                  <article className="workflowAppCard" key={app.id} onClick={() => setSelected(app)} onKeyDown={(event) => { if (event.key === 'Enter') setSelected(app) }} role="button" tabIndex={0}>
                    <div className="workflowAppCardTop">
                      <span className="workflowAppIcon"><Workflow size={24} /></span>
                      <div>
                        <h2>{app.displayName}</h2>
                        <p>{app.toolKey}</p>
                      </div>
                      <span className={`workflowAppStatus ${app.enabled ? 'enabled' : 'disabled'}`}>
                        {app.enabled ? <CheckCircle2 size={13} /> : <Power size={13} />}
                        {app.enabled ? '已启用' : '已停用'}
                      </span>
                    </div>
                    <p className="workflowAppDescription">{app.description || '暂无应用描述'}</p>
                    <div className="workflowAppSurfaceTags">
                      <span className={app.toolEnabled ? 'on' : ''}>智能体工具</span>
                      <span className={app.assistantEnabled ? 'on' : ''}>流程助手</span>
                      <span className={app.apiEnabled ? 'on' : ''}>API</span>
                    </div>
                    <div className="workflowAppCardMeta">
                      <span>v{revision?.version || '-'}</span>
                      <span>{enabledSurfaceCount(app)} 个入口</span>
                      {app.draftChanged ? <span className="changed"><Clock3 size={13} />草稿有更新</span> : <span>已同步发布版本</span>}
                      <ChevronRight size={17} />
                    </div>
                  </article>
                )
              })}
            </div>
          ) : null}
        </section>
      </div>

      {selected ? (
        <div className="workflowAppDetailBackdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setSelected(null) }} role="presentation">
          <aside aria-label={`${selected.displayName} 详情`} className="workflowAppDetail">
            <header>
              <div className="workflowAppDetailTitle"><span className="workflowAppIcon"><Workflow size={24} /></span><div><h2>{selected.displayName}</h2><p>{selected.toolKey}</p></div></div>
              <button aria-label="关闭详情" onClick={() => setSelected(null)} type="button"><X size={18} /></button>
            </header>
            <p className="workflowAppDetailDescription">{selected.description || '暂无应用描述'}</p>

            <dl className="workflowAppDetailList">
              <div><dt>当前版本</dt><dd>v{activeRevision(selected)?.version || '-'}</dd></div>
              <div><dt>更新时间</dt><dd>{formatDate(selected.updatedAt)}</dd></div>
              <div><dt>应用 ID</dt><dd title={selected.id}>{selected.id}</dd></div>
            </dl>

            <section className="workflowAppMasterState">
              <div><strong>流程应用状态</strong><p>停用后全部入口立即停止接受新调用。</p></div>
              <button className={selected.enabled ? 'enabled' : ''} disabled={pendingField === 'enabled'} onClick={() => void toggleApp(selected)} type="button">
                {pendingField === 'enabled' ? <LoaderCircle className="spinning" size={15} /> : <Power size={15} />}
                {selected.enabled ? '停用应用' : '启用应用'}
              </button>
            </section>

            <section className="workflowAppSurfaceSection">
              <div className="workflowAppSectionHeading"><SlidersHorizontal size={16} /><div><strong>调用入口</strong><p>{selected.enabled ? '应用运行中，停用后才能调整入口配置。' : '选择下次启用应用时开放的调用入口。'}</p></div></div>
              {Object.entries(surfaceLabels).map(([field, config]) => {
                const typedField = field as SurfaceField
                const Icon = config.icon
                return (
                  <div className="workflowAppSurfaceRow" key={field}>
                    <span><Icon size={17} /></span>
                    <div><strong>{config.title}</strong><p>{config.description}</p></div>
                    <div className="workflowAppSurfaceActions">
                      {typedField === 'apiEnabled' && selected.apiEnabled ? <button className="workflowApiConfigJump" onClick={() => setApiConfigOpen(true)} type="button">查看 API 配置</button> : null}
                      <button aria-checked={selected[typedField]} className={`workflowAppSwitch ${selected[typedField] ? 'on' : ''}`} disabled={selected.enabled || pendingField !== null} onClick={() => void toggleSurface(selected, typedField)} role="switch" type="button"><i /></button>
                    </div>
                  </div>
                )
              })}
            </section>

            <WorkflowScheduleManager workflowId={selected.sourceWorkflowId} />

            <div className="workflowAppDetailActions">
              <Link href={canvasHref(selected)} onClick={() => prepareCanvasOpen(selected)}><ExternalLink size={15} />打开原工作流画布</Link>
            </div>
          </aside>
          {apiConfigOpen && selected.apiEnabled ? (
            <div className="workflowApiModalBackdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setApiConfigOpen(false) }} role="presentation">
              <section aria-label={`${selected.displayName} API 配置`} aria-modal="true" className="workflowApiModal" role="dialog">
                <header>
                  <div><p>EXTERNAL API</p><h2>{selected.displayName} · API 配置</h2><span>配置服务密钥、请求参数和外部平台调用示例。</span></div>
                  <button aria-label="关闭 API 配置" onClick={() => setApiConfigOpen(false)} type="button"><X size={18} /></button>
                </header>
                <WorkflowApiGuide
                  appEnabled={selected.enabled}
                  revision={activeRevision(selected)}
                  sourceWorkflowId={selected.sourceWorkflowId}
                  workflowAppId={selected.id}
                />
              </section>
            </div>
          ) : null}
        </div>
      ) : null}
      <ToastContainer />
    </main>
  )
}
