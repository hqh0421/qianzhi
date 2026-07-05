'use client'

import { FormEvent, useEffect, useState } from 'react'
import { Pencil, Trash2 } from 'lucide-react'
import type { WorkspaceMcpServer, WorkspaceMcpServerInput } from '@/lib/agent-registry'
import { deleteWorkspaceMcpServer, listWorkspaceMcpServers, saveWorkspaceMcpServer } from '@/lib/agent-registry'
import { RegistrySection } from '@/components/workspace/integrations/registry-section'
import { formatJson, safeJsonParse } from '@/components/workspace/integrations/registry-utils'
import { useToastStore } from '@/stores/toast'

const EMPTY_FORM: WorkspaceMcpServerInput = {
  workspaceId: 'default',
  name: '',
  description: '',
  endpoint: '',
  headers: {},
  enabled: true,
}

export function McpServerManager({
  workspaceId,
  onServersChange,
}: {
  workspaceId: string
  onServersChange?: (servers: WorkspaceMcpServer[]) => void
}) {
  const addToast = useToastStore((s) => s.addToast)
  const [servers, setServers] = useState<WorkspaceMcpServer[]>([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [headersText, setHeadersText] = useState('{}')
  const [form, setForm] = useState<WorkspaceMcpServerInput>({ ...EMPTY_FORM, workspaceId })

  useEffect(() => {
    setForm((current) => ({ ...current, workspaceId }))
    void loadServers()
  }, [workspaceId])

  async function loadServers() {
    setLoading(true)
    try {
      const next = await listWorkspaceMcpServers(workspaceId)
      setServers(next)
      onServersChange?.(next)
    } catch (error) {
      const message = error instanceof Error ? error.message : '加载 MCP Servers 失败'
      addToast('error', message)
    } finally {
      setLoading(false)
    }
  }

  function resetForm() {
    setEditingId(null)
    setForm({ ...EMPTY_FORM, workspaceId })
    setHeadersText('{}')
  }

  function startEdit(server: WorkspaceMcpServer) {
    setEditingId(server.id)
    setForm({
      id: server.id,
      workspaceId: server.workspaceId,
      name: server.name,
      description: server.description,
      endpoint: server.endpoint,
      headers: server.headers,
      enabled: server.enabled,
    })
    setHeadersText(formatJson(server.headers))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    try {
      await saveWorkspaceMcpServer({ ...form, headers: safeJsonParse(headersText) })
      addToast('success', editingId ? 'MCP Server 已更新' : 'MCP Server 已创建')
      resetForm()
      await loadServers()
    } catch (error) {
      const message = error instanceof Error ? error.message : '保存 MCP Server 失败'
      addToast('error', message)
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(server: WorkspaceMcpServer) {
    setDeletingId(server.id)
    try {
      await deleteWorkspaceMcpServer(server.id, workspaceId)
      addToast('success', `已删除 MCP Server: ${server.name}`)
      if (editingId === server.id) resetForm()
      await loadServers()
    } catch (error) {
      const message = error instanceof Error ? error.message : '删除 MCP Server 失败'
      addToast('error', message)
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <RegistrySection
      count={servers.length}
      description="维护可被平台工具节点和 Agent 动态执行器共享的 MCP 服务端配置。"
      onCreate={resetForm}
      onRefresh={() => { void loadServers() }}
      title="MCP Servers"
    >
      <div className="registrySectionBody">
        <div className="registryList">
          {loading && servers.length === 0 ? <div className="registryEmpty">加载中...</div> : null}
          {!loading && servers.length === 0 ? <div className="registryEmpty">暂无 MCP Server，先配置一个连接端点。</div> : null}
          {servers.map((server) => (
            <article className={`registryListItem ${editingId === server.id ? 'active' : ''}`} key={server.id}>
              <div className="registryListItemHeader">
                <strong>{server.name}</strong>
                <span className={`registryStatus ${server.enabled ? 'enabled' : 'disabled'}`}>
                  {server.enabled ? '启用' : '停用'}
                </span>
              </div>
              <p>{server.description || server.endpoint}</p>
              <small>{server.endpoint}</small>
              <div className="registryListItemActions">
                <button className="ghostButton" onClick={() => startEdit(server)} type="button">
                  <Pencil size={14} />
                  编辑
                </button>
                <button className="ghostButton danger" disabled={deletingId === server.id} onClick={() => { void handleDelete(server) }} type="button">
                  <Trash2 size={14} />
                  删除
                </button>
              </div>
            </article>
          ))}
        </div>

        <form className="registryForm" onSubmit={handleSubmit}>
          <div className="registryFormHeader">
            <strong>{editingId ? '编辑 MCP Server' : '新建 MCP Server'}</strong>
            {editingId ? <button className="ghostButton" onClick={resetForm} type="button">取消编辑</button> : null}
          </div>

          <label>
            名称
            <input
              onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))}
              placeholder="例如：internal_mcp"
              required
              type="text"
              value={form.name}
            />
          </label>

          <label>
            描述
            <input
              onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))}
              placeholder="说明该 MCP Server 负责的能力域"
              type="text"
              value={form.description || ''}
            />
          </label>

          <label>
            Endpoint
            <input
              onChange={(event) => setForm((current) => ({ ...current, endpoint: event.target.value }))}
              placeholder="http://mcp.internal/v1"
              required
              type="text"
              value={form.endpoint}
            />
          </label>

          <label>
            Headers JSON
            <textarea
              onChange={(event) => setHeadersText(event.target.value)}
              placeholder='{"Authorization":"Bearer ..."}'
              rows={8}
              value={headersText}
            />
          </label>

          <label className="registryCheckbox">
            <input
              checked={form.enabled}
              onChange={(event) => setForm((current) => ({ ...current, enabled: event.target.checked }))}
              type="checkbox"
            />
            启用后允许加载其下属 MCP tools
          </label>

          <button className="primaryButton wide" disabled={saving} type="submit">
            {saving ? '保存中...' : editingId ? '保存修改' : '创建 MCP Server'}
          </button>
        </form>
      </div>
    </RegistrySection>
  )
}
