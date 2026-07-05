'use client'

import { FormEvent, useEffect, useState } from 'react'
import { Pencil, Trash2 } from 'lucide-react'
import type { WorkspaceSkill, WorkspaceSkillInput } from '@/lib/agent-registry'
import { deleteWorkspaceSkill, listWorkspaceSkills, saveWorkspaceSkill } from '@/lib/agent-registry'
import { useToastStore } from '@/stores/toast'
import { RegistrySection } from '@/components/workspace/integrations/registry-section'

const EMPTY_FORM: WorkspaceSkillInput = {
  workspaceId: 'default',
  name: '',
  description: '',
  content: '',
  enabled: true,
}

export function SkillManager({ workspaceId }: { workspaceId: string }) {
  const addToast = useToastStore((s) => s.addToast)
  const [skills, setSkills] = useState<WorkspaceSkill[]>([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [form, setForm] = useState<WorkspaceSkillInput>({ ...EMPTY_FORM, workspaceId })

  useEffect(() => {
    setForm((current) => ({ ...current, workspaceId }))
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
    setForm({ ...EMPTY_FORM, workspaceId })
  }

  function startEdit(skill: WorkspaceSkill) {
    setEditingId(skill.id)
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
      await saveWorkspaceSkill(form)
      addToast('success', editingId ? 'Skill 已更新' : 'Skill 已创建')
      resetForm()
      await loadSkills()
    } catch (error) {
      const message = error instanceof Error ? error.message : '保存 Skill 失败'
      addToast('error', message)
    } finally {
      setSaving(false)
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

  return (
    <RegistrySection
      count={skills.length}
      description="维护可供 Agent 动态装载的技能文本与行为说明。"
      onCreate={resetForm}
      onRefresh={() => { void loadSkills() }}
      title="Skills"
    >
      <div className="registrySectionBody">
        <div className="registryList">
          {loading && skills.length === 0 ? <div className="registryEmpty">加载中...</div> : null}
          {!loading && skills.length === 0 ? <div className="registryEmpty">暂无 Skill，先创建一个。</div> : null}
          {skills.map((skill) => (
            <article className={`registryListItem ${editingId === skill.id ? 'active' : ''}`} key={skill.id}>
              <div className="registryListItemHeader">
                <strong>{skill.name}</strong>
                <span className={`registryStatus ${skill.enabled ? 'enabled' : 'disabled'}`}>
                  {skill.enabled ? '启用' : '停用'}
                </span>
              </div>
              <p>{skill.description || '暂无描述'}</p>
              <small>{skill.content.slice(0, 120) || '暂无内容'}</small>
              <div className="registryListItemActions">
                <button className="ghostButton" onClick={() => startEdit(skill)} type="button">
                  <Pencil size={14} />
                  编辑
                </button>
                <button className="ghostButton danger" disabled={deletingId === skill.id} onClick={() => { void handleDelete(skill) }} type="button">
                  <Trash2 size={14} />
                  删除
                </button>
              </div>
            </article>
          ))}
        </div>

        <form className="registryForm" onSubmit={handleSubmit}>
          <div className="registryFormHeader">
            <strong>{editingId ? '编辑 Skill' : '新建 Skill'}</strong>
            {editingId ? <button className="ghostButton" onClick={resetForm} type="button">取消编辑</button> : null}
          </div>

          <label>
            名称
            <input
              onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))}
              placeholder="例如：sales_brief_writer"
              required
              type="text"
              value={form.name}
            />
          </label>

          <label>
            描述
            <input
              onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))}
              placeholder="说明这个 skill 的使用场景"
              type="text"
              value={form.description || ''}
            />
          </label>

          <label>
            Skill 内容
            <textarea
              onChange={(event) => setForm((current) => ({ ...current, content: event.target.value }))}
              placeholder="填写 skill 指令或能力说明"
              required
              rows={14}
              value={form.content}
            />
          </label>

          <label className="registryCheckbox">
            <input
              checked={form.enabled}
              onChange={(event) => setForm((current) => ({ ...current, enabled: event.target.checked }))}
              type="checkbox"
            />
            启用后可被动态工具注册器加载
          </label>

          <button className="primaryButton wide" disabled={saving} type="submit">
            {saving ? '保存中...' : editingId ? '保存修改' : '创建 Skill'}
          </button>
        </form>
      </div>
    </RegistrySection>
  )
}
