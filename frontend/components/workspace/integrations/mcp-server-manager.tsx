'use client'

import { FormEvent, useEffect, useState } from 'react'
import { Pencil, Plug, Plus, RefreshCw, Trash2, X } from 'lucide-react'
import type { WorkspaceMcpServer, WorkspaceMcpServerInput } from '@/lib/agent-registry'
import { deleteWorkspaceMcpServer, listWorkspaceMcpServers, saveWorkspaceMcpServer, setWorkspaceMcpServerEnabled } from '@/lib/agent-registry'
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
  const [togglingId, setTogglingId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [headersText, setHeadersText] = useState('{}')
  const [formOpen, setFormOpen] = useState(false)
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
    setFormOpen(false)
    setForm({ ...EMPTY_FORM, workspaceId })
    setHeadersText('{}')
  }

  function startCreate() {
    resetForm()
    setFormOpen(true)
  }

  function startEdit(server: WorkspaceMcpServer) {
    setEditingId(server.id)
    setFormOpen(true)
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

  async function handleToggle(server: WorkspaceMcpServer) {
    setTogglingId(server.id)
    try {
      await setWorkspaceMcpServerEnabled(server.id, workspaceId, !server.enabled)
      addToast('success', `${server.name} 已${server.enabled ? '停用' : '启用'}`)
      await loadServers()
    } catch (error) {
      const message = error instanceof Error ? error.message : '切换启停状态失败'
      addToast('error', message)
    } finally {
      setTogglingId(null)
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
    <section>
      <div className="mcpSectionHead">
        <div>
          <p>本工作区</p>
          <h2>我的 MCP 接入</h2>
          <small>{servers.length} 个连接 · 端点与密钥仅本工作区可见</small>
        </div>
        <div className="mcpSectionActions">
          <button className="ghostButton" onClick={() => { void loadServers() }} type="button">
            <RefreshCw size={14} />
            刷新
          </button>
          <button className="primaryButton" onClick={startCreate} type="button">
            <Plus size={14} />
            手动接入
          </button>
        </div>
      </div>

      {loading && servers.length === 0 ? <div className="marketplaceLoading">正在加载接入列表</div> : null}
      {!loading && servers.length === 0 && !formOpen ? (
        <div className="marketplaceEmpty"><Plug size={22} /><p>还没有接入；从上方「内置 MCP 服务」一键接入，或手动新建。</p></div>
      ) : null}

      {servers.length ? (
        <div className="mcpCompactGrid">
          {servers.map((server) => (
            <article className={`marketplaceCard mcpCollapsible ${editingId === server.id ? 'active' : ''}`} key={server.id}>
              <div className="marketplaceCardTop">
                <span className="marketplacePluginIcon"><Plug size={24} /></span>
                <div className="marketplaceCardTitle">
                  <h2>{server.name}</h2>
                  <span>{server.endpoint.replace(/^https?:\/\//, '').split('/')[0]}</span>
                </div>
              </div>
              <div className="marketplaceCardFooter">
                <div className="marketplaceCardMeta">
                  <span className={`marketplaceStatus ${server.enabled ? 'available' : 'disabled'}`}>
                    {server.enabled ? '启用' : '停用'}
                  </span>
                </div>
                <div className="mcpToolRowActions">
                  <button className="ghostButton" disabled={togglingId === server.id} onClick={() => { void handleToggle(server) }} type="button">
                    {server.enabled ? '停用' : '启用'}
                  </button>
                  <button className="ghostButton" onClick={() => startEdit(server)} type="button">
                    <Pencil size={14} />
                    编辑
                  </button>
                  <button className="ghostButton danger" disabled={deletingId === server.id} onClick={() => { void handleDelete(server) }} type="button">
                    <Trash2 size={14} />
                    删除
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      ) : null}

      {formOpen || editingId ? (
        <div className="marketplaceModalBackdrop" onMouseDown={resetForm} role="presentation">
        <form className="marketplaceProviderModal" onMouseDown={(event) => event.stopPropagation()} onSubmit={handleSubmit}>
          <header className="marketplaceProviderFormHeader">
            <div><p>MCP</p><h2>{editingId ? '编辑 MCP Server' : '手动接入 MCP Server'}</h2></div>
            <button aria-label="关闭" className="marketplaceCardAction" onClick={resetForm} type="button"><X size={19} /></button>
          </header>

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
              rows={6}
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

          <div className="marketplaceProviderFormActions">
            <button className="ghostButton" onClick={resetForm} type="button">取消</button>
            <button className="marketplaceInstallButton" disabled={saving} type="submit">
              {saving ? '保存中...' : editingId ? '保存修改' : '创建 MCP Server'}
            </button>
          </div>
        </form>
        </div>
      ) : null}
    </section>
  )
}
