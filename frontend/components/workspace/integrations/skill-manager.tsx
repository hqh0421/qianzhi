'use client'

import { FormEvent, useEffect, useState } from 'react'
import { Download, Pencil, Plus, Puzzle, RefreshCw, Trash2, X } from 'lucide-react'
import type { WorkspaceSkill, WorkspaceSkillImportInput, WorkspaceSkillInput, WorkspaceSkillPreview, WorkspaceSkillRegistryResult } from '@/lib/agent-registry'
import {
  deleteWorkspaceSkill,
  importWorkspaceSkill,
  listWorkspaceSkills,
  previewWorkspaceSkill,
  saveWorkspaceSkill,
  searchWorkspaceSkillRegistry,
  syncWorkspaceSkill,
  updateWorkspaceSkillEnabled,
  updateWorkspaceSkillTrust,
  uploadWorkspaceSkillPackage,
} from '@/lib/agent-registry'
import { useToastStore } from '@/stores/toast'

const EMPTY_FORM: WorkspaceSkillInput = {
  workspaceId: 'default',
  name: '',
  description: '',
  content: '',
  enabled: true,
}

const EMPTY_IMPORT_FORM: WorkspaceSkillImportInput = {
  workspaceId: 'default',
  sourceType: 'skillhub',
  registryUrl: 'https://skill.xfyun.cn',
  namespace: 'global',
  slug: '',
  version: 'latest',
  sourceUrl: '',
  sourcePath: '',
  authToken: '',
  enabled: true,
}

export function SkillManager({ workspaceId }: { workspaceId: string }) {
  const addToast = useToastStore((s) => s.addToast)
  const [skills, setSkills] = useState<WorkspaceSkill[]>([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [previewing, setPreviewing] = useState(false)
  const [preview, setPreview] = useState<WorkspaceSkillPreview | null>(null)
  const [registryQuery, setRegistryQuery] = useState('')
  const [registryResults, setRegistryResults] = useState<WorkspaceSkillRegistryResult[]>([])
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [syncingId, setSyncingId] = useState<string | null>(null)
  const [togglingId, setTogglingId] = useState<string | null>(null)
  const [trustingId, setTrustingId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [formOpen, setFormOpen] = useState(false)
  const [editorMode, setEditorMode] = useState<'manual' | 'upload' | 'skillhub' | 'github' | 'url'>('manual')
  const [packageFile, setPackageFile] = useState<File | null>(null)
  const [form, setForm] = useState<WorkspaceSkillInput>({ ...EMPTY_FORM, workspaceId })
  const [importForm, setImportForm] = useState<WorkspaceSkillImportInput>({ ...EMPTY_IMPORT_FORM, workspaceId })

  useEffect(() => {
    setForm((current) => ({ ...current, workspaceId }))
    setImportForm((current) => ({ ...current, workspaceId }))
    void loadSkills()
  }, [workspaceId])

  async function loadSkills() {
    setLoading(true)
    try {
      setSkills(await listWorkspaceSkills(workspaceId))
    } catch (error) {
      const message = error instanceof Error ? error.message : '加载 Skills 失败'
      addToast('error', message)
    } finally {
      setLoading(false)
    }
  }

  function resetForm() {
    setEditingId(null)
    setEditorMode('manual')
    setFormOpen(false)
    setForm({ ...EMPTY_FORM, workspaceId })
    setImportForm({ ...EMPTY_IMPORT_FORM, workspaceId })
    setPackageFile(null)
    setPreview(null)
  }

  function startCreate() {
    resetForm()
    setFormOpen(true)
  }

  function startEdit(skill: WorkspaceSkill) {
    setEditingId(skill.id)
    setEditorMode('manual')
    setForm({
      id: skill.id,
      workspaceId: skill.workspaceId,
      name: skill.name,
      description: skill.description,
      content: skill.content,
      enabled: skill.enabled,
    })
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    try {
      if (editorMode === 'manual') {
        await saveWorkspaceSkill(form)
        addToast('success', editingId ? 'Skill 已更新' : 'Skill 已创建')
      } else if (editorMode === 'upload') {
        if (!packageFile) throw new Error('请选择 Skill Markdown 或 ZIP 包')
        await uploadWorkspaceSkillPackage(packageFile, importForm.enabled)
        addToast('success', 'Skill 包已上传并安装')
      } else {
        await importWorkspaceSkill({ ...importForm, sourceType: editorMode })
        addToast('success', 'Skill 已从远程生态安装')
      }
      resetForm()
      await loadSkills()
    } catch (error) {
      const message = error instanceof Error ? error.message : '保存 Skill 失败'
      addToast('error', message)
    } finally {
      setSaving(false)
    }
  }

  async function handlePreview() {
    if (editorMode === 'manual' || editorMode === 'upload') return
    setPreviewing(true)
    try {
      setPreview(await previewWorkspaceSkill({ ...importForm, sourceType: editorMode }))
      addToast('success', 'Skill 包校验通过，可确认安装')
    } catch (error) {
      setPreview(null)
      addToast('error', error instanceof Error ? error.message : '预览 Skill 失败')
    } finally {
      setPreviewing(false)
    }
  }

  async function handleRegistrySearch() {
    if (!importForm.registryUrl || !registryQuery.trim()) return
    setPreviewing(true)
    try {
      setRegistryResults(await searchWorkspaceSkillRegistry(importForm.registryUrl, registryQuery.trim()))
    } catch (error) {
      addToast('error', error instanceof Error ? error.message : '搜索 Registry 失败')
    } finally {
      setPreviewing(false)
    }
  }

  async function handleSync(skill: WorkspaceSkill) {
    setSyncingId(skill.id)
    try {
      await syncWorkspaceSkill(skill.id)
      addToast('success', `已同步 Skill: ${skill.name}`)
      await loadSkills()
    } catch (error) {
      const message = error instanceof Error ? error.message : '同步 Skill 失败'
      addToast('error', message)
    } finally {
      setSyncingId(null)
    }
  }

  async function handleDelete(skill: WorkspaceSkill) {
    setDeletingId(skill.id)
    try {
      await deleteWorkspaceSkill(skill.id, workspaceId)
      addToast('success', `已删除 Skill: ${skill.name}`)
      if (editingId === skill.id) resetForm()
      await loadSkills()
    } catch (error) {
      const message = error instanceof Error ? error.message : '删除 Skill 失败'
      addToast('error', message)
    } finally {
      setDeletingId(null)
    }
  }

  async function handleToggle(skill: WorkspaceSkill) {
    setTogglingId(skill.id)
    try {
      await updateWorkspaceSkillEnabled(skill.id, !skill.enabled)
      addToast('success', `已${!skill.enabled ? '启用' : '停用'} Skill: ${skill.name}`)
      await loadSkills()
    } catch (error) {
      const message = error instanceof Error ? error.message : '切换 Skill 状态失败'
      addToast('error', message)
    } finally {
      setTogglingId(null)
    }
  }

  async function handleTrust(skill: WorkspaceSkill) {
    const nextStatus = skill.trustStatus === 'verified' ? 'unverified' : 'verified'
    if (nextStatus === 'verified') {
      const approved = window.confirm(
        `确认审核并允许 Skill「${skill.name}」在隔离 Skill Runner 中执行其 Python 代码吗？`,
      )
      if (!approved) return
    }
    setTrustingId(skill.id)
    try {
      await updateWorkspaceSkillTrust(skill.id, nextStatus)
      addToast('success', nextStatus === 'verified' ? `已审核 Skill: ${skill.name}` : `已撤销 Skill 执行权限: ${skill.name}`)
      await loadSkills()
    } catch (error) {
      const message = error instanceof Error ? error.message : '更新 Skill 审核状态失败'
      addToast('error', message)
    } finally {
      setTrustingId(null)
    }
  }

  return (
    <section>
      <div className="mcpSectionHead">
        <div>
          <p>能力管理</p>
          <h2>助手技能</h2>
          <small>{skills.length} 个技能 · 声明了执行入口的可经审核后由沙箱运行</small>
        </div>
        <div className="mcpSectionActions">
          <button className="ghostButton" onClick={() => { void loadSkills() }} type="button">
            <RefreshCw size={14} />
            刷新
          </button>
          <button className="primaryButton" onClick={startCreate} type="button">
            <Plus size={14} />
            新建 / 接入
          </button>
        </div>
      </div>

      {loading && skills.length === 0 ? <div className="marketplaceLoading">正在加载技能</div> : null}
      {!loading && skills.length === 0 && !formOpen && !editingId ? (
        <div className="marketplaceEmpty"><Puzzle size={22} /><p>暂无技能；点「新建 / 接入」手工创建或从远程安装。</p></div>
      ) : null}

      <div className="marketplaceGrid">
        {skills.map((skill) => (
          <article className="marketplaceCard mcpCollapsible" key={skill.id} style={{ minHeight: 0 }}>
            <div className="marketplaceCardTop">
              <span className="marketplacePluginIcon"><Puzzle size={24} /></span>
              <div className="marketplaceCardTitle">
                <h2>{skill.name}</h2>
                <span>
                  {skill.sourceType === 'builtin'
                    ? `系统内置 · ${skill.version || skill.sourceRef}`
                    : skill.sourceType === 'manual'
                      ? '手工创建'
                      : skill.sourceType === 'upload'
                        ? '本地包上传'
                        : skill.sourceType}
                </span>
              </div>
            </div>
            <p className="marketplaceCardDescription">{skill.description || '暂无描述'}</p>
            <div className="marketplaceCardFooter">
              <div className="marketplaceCardMeta">
                <span className={`marketplaceStatus ${skill.enabled ? 'available' : 'disabled'}`}>
                  {skill.enabled ? '启用' : '停用'}
                </span>
                {skill.executable ? (
                  <span className={`marketplaceStatus ${skill.trustStatus === 'verified' ? 'available' : 'configuration_required'}`}>
                    {skill.trustStatus === 'verified' ? '可执行' : '待审核执行'}
                  </span>
                ) : null}
              </div>
              <div className="mcpToolRowActions">
                <button className="ghostButton" disabled={togglingId === skill.id} onClick={() => { void handleToggle(skill) }} type="button">
                  {skill.enabled ? '停用' : '启用'}
                </button>
                {skill.sourceType !== 'builtin' && skill.executable ? (
                  <button className="ghostButton" disabled={trustingId === skill.id} onClick={() => { void handleTrust(skill) }} type="button">
                    {trustingId === skill.id
                      ? '处理中…'
                      : skill.trustStatus === 'verified' ? '撤销执行' : '审核执行'}
                  </button>
                ) : null}
                {!['manual', 'upload'].includes(skill.sourceType) ? (
                  <button className="ghostButton" disabled={syncingId === skill.id} onClick={() => { void handleSync(skill) }} type="button">
                    <RefreshCw size={13} />
                    同步
                  </button>
                ) : null}
                {skill.sourceType !== 'builtin' ? (
                  <>
                    <button className="ghostButton" onClick={() => startEdit(skill)} type="button">
                      <Pencil size={13} />
                    </button>
                    <button className="ghostButton danger" disabled={deletingId === skill.id} onClick={() => { void handleDelete(skill) }} type="button">
                      <Trash2 size={13} />
                    </button>
                  </>
                ) : null}
              </div>
            </div>
          </article>
        ))}
      </div>

      {formOpen || editingId ? (
        <div className="marketplaceModalBackdrop" onMouseDown={resetForm} role="presentation">
        <form className="marketplaceProviderModal" onMouseDown={(event) => event.stopPropagation()} onSubmit={handleSubmit}>
          <header className="marketplaceProviderFormHeader">
            <div><p>Skills</p><h2>{editingId ? '编辑 Skill' : editorMode === 'manual' ? '新建 Skill' : '安装远程 Skill'}</h2></div>
            <button aria-label="关闭" className="marketplaceCardAction" onClick={resetForm} type="button"><X size={19} /></button>
          </header>

          {!editingId ? (
            <label>
              接入方式
              <select
                onChange={(event) => setEditorMode(event.target.value as typeof editorMode)}
                value={editorMode}
              >
                <option value="manual">手工创建</option>
                <option value="upload">上传本地 Skill 包</option>
                <option value="skillhub">SkillHub 注册中心</option>
                <option value="github">GitHub SKILL.md / 目录</option>
                <option value="url">直接 URL</option>
              </select>
            </label>
          ) : null}

          {editorMode === 'skillhub' ? (
            <>
              <label>
                Registry URL
                <input
                  onChange={(event) => setImportForm((current) => ({ ...current, registryUrl: event.target.value }))}
                  placeholder="https://skill.xfyun.cn"
                  required
                  type="url"
                  value={importForm.registryUrl || ''}
                />
              </label>
              <label>
                搜索 Registry
                <input onChange={(event) => setRegistryQuery(event.target.value)} placeholder="名称、描述或关键词" value={registryQuery} />
              </label>
              <button className="ghostButton" disabled={previewing || !registryQuery.trim()} onClick={() => { void handleRegistrySearch() }} type="button">
                搜索可安装 Skills
              </button>
              {registryResults.map((item) => (
                <button
                  className="ghostButton"
                  key={`${item.namespace}/${item.slug}`}
                  onClick={() => {
                    setImportForm((current) => ({ ...current, namespace: item.namespace, slug: item.slug, version: item.version }))
                    setPreview(null)
                  }}
                  type="button"
                >
                  {item.name} · {item.namespace}/{item.slug} · {item.version}
                </button>
              ))}
              <label>
                Namespace
                <input
                  onChange={(event) => setImportForm((current) => ({ ...current, namespace: event.target.value }))}
                  placeholder="global 或团队命名空间"
                  required
                  value={importForm.namespace || ''}
                />
              </label>
              <label>
                Skill slug
                <input
                  onChange={(event) => setImportForm((current) => ({ ...current, slug: event.target.value }))}
                  placeholder="例如：pdf-toolkit"
                  required
                  value={importForm.slug || ''}
                />
              </label>
              <label>
                版本或标签
                <input
                  onChange={(event) => setImportForm((current) => ({ ...current, version: event.target.value }))}
                  placeholder="latest / stable / 1.2.3"
                  value={importForm.version || ''}
                />
              </label>
              <label>
                API Token（公开 Skill 可留空）
                <input
                  autoComplete="off"
                  onChange={(event) => setImportForm((current) => ({ ...current, authToken: event.target.value }))}
                  type="password"
                  value={importForm.authToken || ''}
                />
              </label>
            </>
          ) : null}

          {editorMode === 'upload' ? (
            <label>
              Skill Markdown 或 ZIP 包
              <input
                accept=".md,.zip,.skill,text/markdown,application/zip"
                onChange={(event) => setPackageFile(event.target.files?.[0] || null)}
                required
                type="file"
              />
            </label>
          ) : null}

          {editorMode === 'github' || editorMode === 'url' ? (
            <>
              <label>
                {editorMode === 'github' ? 'GitHub blob/tree URL' : 'SKILL.md 或包 URL'}
                <input
                  onChange={(event) => setImportForm((current) => ({ ...current, sourceUrl: event.target.value }))}
                  placeholder={editorMode === 'github' ? 'https://github.com/org/repo/tree/main/skills/example' : 'https://example.com/skill.zip'}
                  required
                  type="url"
                  value={importForm.sourceUrl || ''}
                />
              </label>
              <label>
                包内 Skill 路径（可选）
                <input
                  onChange={(event) => setImportForm((current) => ({ ...current, sourcePath: event.target.value }))}
                  placeholder="skills/example"
                  value={importForm.sourcePath || ''}
                />
              </label>
            </>
          ) : null}

          {editorMode === 'manual' ? <label>
            名称
            <input
              onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))}
              placeholder="例如：sales_brief_writer"
              required
              type="text"
              value={form.name}
            />
          </label> : null}

          {!['manual', 'upload'].includes(editorMode) ? (
            <>
              <button className="ghostButton" disabled={previewing} onClick={() => { void handlePreview() }} type="button">
                {previewing ? '校验中…' : '预览并校验安装包'}
              </button>
              {preview ? (
                <div className="registryListItem">
                  <strong>{preview.name} {preview.version ? `· ${preview.version}` : ''}</strong>
                  <p>{preview.description || '暂无描述'}</p>
                  <small>
                    {preview.packageFilename} · {(preview.packageSize / 1024).toFixed(1)} KB · {preview.contentHash.slice(0, 12)}
                    {preview.executable ? ' · 包含 Runner 入口，安装后仍需人工审核' : ' · 仅指令内容'}
                  </small>
                </div>
              ) : null}
            </>
          ) : null}

          {editorMode === 'manual' ? <label>
            描述
            <input
              onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))}
              placeholder="说明这个 skill 的使用场景"
              type="text"
              value={form.description || ''}
            />
          </label> : null}

          {editorMode === 'manual' ? <label>
            Skill 内容
            <textarea
              onChange={(event) => setForm((current) => ({ ...current, content: event.target.value }))}
              placeholder="填写 skill 指令或能力说明"
              required
              rows={14}
              value={form.content}
            />
          </label> : null}

          <label className="registryCheckbox">
            <input
              checked={editorMode === 'manual' ? form.enabled : importForm.enabled}
              onChange={(event) => {
                if (editorMode === 'manual') setForm((current) => ({ ...current, enabled: event.target.checked }))
                else setImportForm((current) => ({ ...current, enabled: event.target.checked }))
              }}
              type="checkbox"
            />
            启用后可被 Agent 按需发现和加载
          </label>

          <div className="marketplaceProviderFormActions">
            <button className="ghostButton" onClick={resetForm} type="button">取消</button>
            <button className="marketplaceInstallButton" disabled={saving} type="submit">
              {saving ? '处理中...' : editingId ? '保存修改' : editorMode === 'manual' ? '创建 Skill' : editorMode === 'upload' ? '上传并安装' : '安装 Skill'}
            </button>
          </div>
        </form>
        </div>
      ) : null}
    </section>
  )
}
