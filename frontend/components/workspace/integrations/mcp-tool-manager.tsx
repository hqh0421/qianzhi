'use client'

import { FormEvent, useEffect, useMemo, useState } from 'react'
import { Pencil, Plus, Puzzle, RefreshCw, Trash2, X } from 'lucide-react'
import type { WorkspaceMcpServer, WorkspaceMcpTool, WorkspaceMcpToolInput } from '@/lib/agent-registry'
import { deleteWorkspaceMcpTool, listWorkspaceMcpTools, saveWorkspaceMcpTool, setWorkspaceMcpToolEnabled } from '@/lib/agent-registry'
import { formatJson, safeJsonParse } from '@/components/workspace/integrations/registry-utils'
import { useToastStore } from '@/stores/toast'

const EMPTY_FORM: WorkspaceMcpToolInput = {
  workspaceId: 'default',
  serverId: '',
  name: '',
  title: '',
  description: '',
  toolName: '',
  inputSchema: {},
  config: {},
  enabled: true,
  exposed: true,
}

export function McpToolManager({
  workspaceId,
  servers,
}: {
  workspaceId: string
  servers: WorkspaceMcpServer[]
}) {
  const addToast = useToastStore((s) => s.addToast)
  const [tools, setTools] = useState<WorkspaceMcpTool[]>([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [togglingId, setTogglingId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [schemaText, setSchemaText] = useState('{}')
  const [configText, setConfigText] = useState('{}')
  const [form, setForm] = useState<WorkspaceMcpToolInput>({ ...EMPTY_FORM, workspaceId })

  const serverNameMap = useMemo(() => Object.fromEntries(servers.map((item) => [item.id, item.name])), [servers])

  useEffect(() => {
    setForm((current) => ({
      ...current,
      workspaceId,
      serverId: current.serverId || servers[0]?.id || '',
    }))
    void loadTools()
  }, [workspaceId, servers])

  async function loadTools() {
    setLoading(true)
    try {
      setTools(await listWorkspaceMcpTools(workspaceId))
    } catch (error) {
      const message = error instanceof Error ? error.message : '加载 MCP Tools 失败'
      addToast('error', message)
    } finally {
      setLoading(false)
    }
  }

  function resetForm() {
    setEditingId(null)
    setSchemaText('{}')
    setConfigText('{}')
    setForm({
      ...EMPTY_FORM,
      workspaceId,
      serverId: servers[0]?.id || '',
    })
  }

  function startCreate() {
    resetForm()
  }

  function startEdit(tool: WorkspaceMcpTool) {
    setEditingId(tool.id)
    setForm({
      id: tool.id,
      workspaceId: tool.workspaceId,
      serverId: tool.serverId,
      name: tool.name,
      title: tool.title,
      description: tool.description,
      toolName: tool.toolName,
      inputSchema: tool.inputSchema,
      config: tool.config,
      enabled: tool.enabled,
      exposed: tool.exposed,
    })
    setSchemaText(formatJson(tool.inputSchema))
    setConfigText(formatJson(tool.config))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    try {
      await saveWorkspaceMcpTool({
        ...form,
        inputSchema: safeJsonParse(schemaText),
        config: safeJsonParse(configText),
      })
      addToast('success', editingId ? 'MCP Tool 已更新' : 'MCP Tool 已创建')
      resetForm()
      await loadTools()
    } catch (error) {
      const message = error instanceof Error ? error.message : '保存 MCP Tool 失败'
      addToast('error', message)
    } finally {
      setSaving(false)
    }
  }

  async function handleToggle(tool: WorkspaceMcpTool) {
    setTogglingId(tool.id)
    try {
      await setWorkspaceMcpToolEnabled(tool.id, workspaceId, !tool.enabled)
      addToast('success', `${tool.title || tool.name} 已${tool.enabled ? '停用' : '启用'}`)
      await loadTools()
    } catch (error) {
      const message = error instanceof Error ? error.message : '切换启停状态失败'
      addToast('error', message)
    } finally {
      setTogglingId(null)
    }
  }

  async function handleDelete(tool: WorkspaceMcpTool) {
    setDeletingId(tool.id)
    try {
      await deleteWorkspaceMcpTool(tool.id, workspaceId)
      addToast('success', `已删除 MCP Tool: ${tool.name}`)
      if (editingId === tool.id) resetForm()
      await loadTools()
    } catch (error) {
      const message = error instanceof Error ? error.message : '删除 MCP Tool 失败'
      addToast('error', message)
    } finally {
      setDeletingId(null)
    }
  }

  const grouped = useMemo(() => {
    const map = new Map<string, WorkspaceMcpTool[]>()
    for (const tool of tools) {
      const bucket = map.get(tool.serverId) || []
      bucket.push(tool)
      map.set(tool.serverId, bucket)
    }
    return Array.from(map.entries())
  }, [tools])

  return (
    <section>
      <div className="mcpSectionHead">
        <div>
          <p>能力清单</p>
          <h2>MCP 工具</h2>
          <small>{tools.length} 个工具 · 按接入服务分组，默认收起</small>
        </div>
        <div className="mcpSectionActions">
          <button className="ghostButton" onClick={() => { void loadTools() }} type="button">
            <RefreshCw size={14} />
            刷新
          </button>
          <button className="primaryButton" onClick={startCreate} type="button">
            <Plus size={14} />
            手动注册
          </button>
        </div>
      </div>

      {loading && tools.length === 0 ? <div className="marketplaceLoading">正在加载工具</div> : null}
      {!loading && tools.length === 0 && !editingId ? (
        <div className="marketplaceEmpty"><Puzzle size={22} /><p>暂无 MCP 工具；接入内置服务后自动出现在这里。</p></div>
      ) : null}

      {grouped.map(([serverId, serverTools]) => (
        <details className="mcpToolGroup" key={serverId} open={grouped.length === 1}>
          <summary>
            <span>{serverNameMap[serverId] || serverId}</span>
            <small>{serverTools.length} 个工具 · {serverTools.filter((tool) => tool.enabled).length} 启用</small>
          </summary>
          <div className="mcpToolGroupBody">
            {serverTools.map((tool) => (
              <div className="mcpToolRow" key={tool.id}>
                <div className="mcpToolRowMain">
                  <strong>{tool.title || tool.name}</strong>
                  <small>{tool.toolName}{tool.description ? ` · ${tool.description.slice(0, 80)}` : ''}</small>
                </div>
                <div className="mcpToolRowActions">
                  <span className={`registryStatus ${tool.enabled ? 'enabled' : 'disabled'}`}>
                    {tool.enabled ? '启用' : '停用'}
                  </span>
                  <button className="ghostButton" disabled={togglingId === tool.id} onClick={() => { void handleToggle(tool) }} type="button">
                    {tool.enabled ? '停用' : '启用'}
                  </button>
                  <button className="ghostButton" onClick={() => startEdit(tool)} type="button">
                    <Pencil size={13} />
                  </button>
                  <button className="ghostButton danger" disabled={deletingId === tool.id} onClick={() => { void handleDelete(tool) }} type="button">
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </details>
      ))}

      {editingId ? (
        <div className="marketplaceModalBackdrop" onMouseDown={resetForm} role="presentation">
        <form className="marketplaceProviderModal" onMouseDown={(event) => event.stopPropagation()} onSubmit={handleSubmit}>
          <header className="marketplaceProviderFormHeader">
            <div><p>MCP</p><h2>编辑 MCP Tool</h2></div>
            <button aria-label="关闭" className="marketplaceCardAction" onClick={resetForm} type="button"><X size={19} /></button>
          </header>

          <label>
            所属 Server
            <select
              onChange={(event) => setForm((current) => ({ ...current, serverId: event.target.value }))}
              required
              value={form.serverId}
            >
              <option value="" disabled>请选择 MCP Server</option>
              {servers.map((server) => (
                <option key={server.id} value={server.id}>{server.name}</option>
              ))}
            </select>
          </label>

          <div className="registryFieldGrid">
            <label>
              展示标题
              <input
                onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))}
                type="text"
                value={form.title || ''}
              />
            </label>

            <label>
              真实 Tool Name
              <input
                onChange={(event) => setForm((current) => ({ ...current, toolName: event.target.value }))}
                required
                type="text"
                value={form.toolName}
              />
            </label>
          </div>

          <label>
            描述
            <input
              onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))}
              type="text"
              value={form.description || ''}
            />
          </label>

          <label>
            Input Schema JSON
            <textarea
              onChange={(event) => setSchemaText(event.target.value)}
              rows={8}
              value={schemaText}
            />
          </label>

          <label>
            执行配置 JSON
            <textarea
              onChange={(event) => setConfigText(event.target.value)}
              rows={6}
              value={configText}
            />
          </label>

          <div className="registryCheckboxGroup">
            <label className="registryCheckbox">
              <input
                checked={form.enabled}
                onChange={(event) => setForm((current) => ({ ...current, enabled: event.target.checked }))}
                type="checkbox"
              />
              启用
            </label>
            <label className="registryCheckbox">
              <input
                checked={form.exposed}
                onChange={(event) => setForm((current) => ({ ...current, exposed: event.target.checked }))}
                type="checkbox"
              />
              对 Agent 暴露
            </label>
          </div>

          <div className="marketplaceProviderFormActions">
            <button className="ghostButton" onClick={resetForm} type="button">取消</button>
            <button className="marketplaceInstallButton" disabled={saving} type="submit">
              {saving ? '保存中...' : '保存修改'}
            </button>
          </div>
        </form>
        </div>
      ) : null}
    </section>
  )
}
