'use client'

import { FormEvent, useEffect, useMemo, useState } from 'react'
import { Pencil, Trash2 } from 'lucide-react'
import type { WorkspaceMcpServer, WorkspaceMcpTool, WorkspaceMcpToolInput } from '@/lib/agent-registry'
import { deleteWorkspaceMcpTool, listWorkspaceMcpTools, saveWorkspaceMcpTool } from '@/lib/agent-registry'
import { RegistrySection } from '@/components/workspace/integrations/registry-section'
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

  return (
    <RegistrySection
      count={tools.length}
      description="维护暴露给 Agent 的 MCP tool 定义、入参 schema 与执行配置。"
      onCreate={resetForm}
      onRefresh={() => { void loadTools() }}
      title="MCP Tools"
    >
      <div className="registrySectionBody">
        <div className="registryList">
          {loading && tools.length === 0 ? <div className="registryEmpty">加载中...</div> : null}
          {!loading && tools.length === 0 ? <div className="registryEmpty">暂无 MCP Tool，先从一个 server 下挂载工具。</div> : null}
          {tools.map((tool) => (
            <article className={`registryListItem ${editingId === tool.id ? 'active' : ''}`} key={tool.id}>
              <div className="registryListItemHeader">
                <strong>{tool.title || tool.name}</strong>
                <span className={`registryStatus ${tool.enabled ? 'enabled' : 'disabled'}`}>
                  {tool.enabled ? '启用' : '停用'}
                </span>
              </div>
              <p>{tool.description || tool.toolName}</p>
              <small>{serverNameMap[tool.serverId] || tool.serverId} / {tool.toolName}</small>
              <div className="registryTagRow">
                <span className={`registryStatus ${tool.exposed ? 'enabled' : 'disabled'}`}>
                  {tool.exposed ? '对 Agent 暴露' : '仅注册不暴露'}
                </span>
              </div>
              <div className="registryListItemActions">
                <button className="ghostButton" onClick={() => startEdit(tool)} type="button">
                  <Pencil size={14} />
                  编辑
                </button>
                <button className="ghostButton danger" disabled={deletingId === tool.id} onClick={() => { void handleDelete(tool) }} type="button">
                  <Trash2 size={14} />
                  删除
                </button>
              </div>
            </article>
          ))}
        </div>

        <form className="registryForm" onSubmit={handleSubmit}>
          <div className="registryFormHeader">
            <strong>{editingId ? '编辑 MCP Tool' : '新建 MCP Tool'}</strong>
            {editingId ? <button className="ghostButton" onClick={resetForm} type="button">取消编辑</button> : null}
          </div>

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

          <label>
            注册名
            <input
              onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))}
              placeholder="例如：fetch_quotes"
              required
              type="text"
              value={form.name}
            />
          </label>

          <div className="registryFieldGrid">
            <label>
              展示标题
              <input
                onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))}
                placeholder="页面和日志中的可读名称"
                type="text"
                value={form.title || ''}
              />
            </label>

            <label>
              真实 Tool Name
              <input
                onChange={(event) => setForm((current) => ({ ...current, toolName: event.target.value }))}
                placeholder="下游 MCP 服务真实工具名"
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
              placeholder="描述该工具的用途、风险和适用场景"
              type="text"
              value={form.description || ''}
            />
          </label>

          <label>
            Input Schema JSON
            <textarea
              onChange={(event) => setSchemaText(event.target.value)}
              placeholder='{"type":"object","properties":{"query":{"type":"string"}}}'
              rows={8}
              value={schemaText}
            />
          </label>

          <label>
            执行配置 JSON
            <textarea
              onChange={(event) => setConfigText(event.target.value)}
              placeholder='{"timeoutMs":15000}'
              rows={8}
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

          <button className="primaryButton wide" disabled={saving || servers.length === 0} type="submit">
            {saving ? '保存中...' : editingId ? '保存修改' : '创建 MCP Tool'}
          </button>
          {servers.length === 0 ? <div className="registryHint">请先创建 MCP Server，再注册工具。</div> : null}
        </form>
      </div>
    </RegistrySection>
  )
}
