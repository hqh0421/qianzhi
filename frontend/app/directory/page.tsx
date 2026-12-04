'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { useAuth } from '@/components/auth/auth-boundary'
import { ArrowLeft, Network, Plus, RefreshCcw, X } from 'lucide-react'
import {
  createGroup,
  deleteGroup,
  getBinding,
  getDirectoryTree,
  refreshDirectory,
  setBinding as setDirectoryBindingApi,
  setMemberGroup,
  updateGroup,
  type DirectoryGroup,
  type DirectoryTree,
} from '@/lib/directory'
import './directory.css'

// 01/FR-V2-3 组织目录薄管理页：目录事实源在 Casdoor，本页为代理管理面
// （写路径经千智代理转发 Casdoor Admin API；千智库内不存部门树）。

interface TreeNode extends DirectoryGroup {
  children: TreeNode[]
}

function buildTree(groups: DirectoryGroup[]): TreeNode[] {
  const nodes = groups.map((g) => ({ ...g, children: [] as TreeNode[] }))
  const byName = new Map(nodes.map((n) => [n.name, n]))
  const roots: TreeNode[] = []
  for (const node of nodes) {
    const parent = node.parentId ? byName.get(node.parentId) : undefined
    if (parent) parent.children.push(node)
    else roots.push(node)
  }
  return roots
}

export default function DirectoryPage() {
  const { user } = useAuth()
  const [tree, setTree] = useState<DirectoryTree | null>(null)
  const [binding, setBinding] = useState<string>('')
  const [bindingInput, setBindingInput] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [creating, setCreating] = useState<{ parent: string; name: string; displayName: string } | null>(null)
  const [editing, setEditing] = useState<{ name: string; displayName: string } | null>(null)
  const [member, setMember] = useState<{ group: string; userName: string } | null>(null)

  const reload = useCallback(
    async (force = false) => {
      setLoading(true)
      setError('')
      try {
        const [t, b] = await Promise.all([getDirectoryTree(force), getBinding()])
        setTree(t)
        setBinding(b.bound ? (b.casdoorOrgName ?? '') : '')
        setBindingInput(b.bound ? (b.casdoorOrgName ?? '') : '')
      } catch (err) {
        setError(err instanceof Error ? err.message : '加载失败')
      } finally {
        setLoading(false)
      }
    },
    [],
  )

  useEffect(() => {
    if (user) void reload()
  }, [user, reload])

  async function run(action: () => Promise<unknown>, okMessage: string, refreshAfter = true) {
    setError('')
    try {
      await action()
      setNotice(okMessage)
      if (refreshAfter) await reload(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : '操作失败')
    }
  }

  const renderNode = (node: TreeNode, depth: number) => (
    <div key={node.name}>
      <div className="dirRow" style={{ paddingLeft: 8 + depth * 20 }}>
        <span className="dirName">{node.displayName || node.name}</span>
        <span className="dirMeta">{node.name}</span>
        <div className="dirRowActions">
          <button
            type="button"
            className="dirBtn"
            onClick={() => setCreating({ parent: node.name, name: '', displayName: '' })}
          >
            +子分组
          </button>
          <button
            type="button"
            className="dirBtn"
            onClick={() => setEditing({ name: node.name, displayName: node.displayName || '' })}
          >
            改名
          </button>
          <button
            type="button"
            className="dirBtn danger"
            onClick={() =>
              window.confirm(`删除分组 ${node.name}？子分组与成员归属需先处理。`) &&
              void run(() => deleteGroup(node.name), '已删除')
            }
          >
            删除
          </button>
          <button type="button" className="dirBtn" onClick={() => setMember({ group: node.name, userName: '' })}>
            成员归属
          </button>
        </div>
      </div>
      {node.children.map((child) => renderNode(child, depth + 1))}
    </div>
  )

  const sortedRoots = useMemo(() => {
    // buildTree already treats groups whose parentId is missing as roots,
    // so pass the full list; filtering to roots first would drop every subtree.
    return buildTree(tree?.groups ?? [])
  }, [tree])

  return (
    <main className="dirResourcePage">
      <div className="dirTopBreadcrumb">
        <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
        <span>/</span>
        <span className="current">组织目录</span>
      </div>

      <section className="dirResourceHeader">
        <div className="dirResourceTitle">
          <span className="dirResourceIcon">
            <Network size={20} />
          </span>
          <div className="dirResourceTitleText">
            <h1>组织目录</h1>
            <p>
              目录事实源为 Casdoor 组织树；本页为代理管理面，变更即时生效并留审计。
              {tree?.stale ? <strong className="dirStale">（当前为陈旧缓存——Casdoor 暂不可达）</strong> : null}
            </p>
          </div>
        </div>
        <div className="dirHeaderActions">
          <button
            className="dirButton"
            disabled={!binding || loading}
            onClick={() => void run(() => refreshDirectory(), '已强制刷新')}
            type="button"
          >
            <RefreshCcw size={14} /> 强制刷新
          </button>
        </div>
      </section>

      {error ? <div className="dirBanner dirBannerError">{error}</div> : null}
      {notice ? <div className="dirBanner">{notice}</div> : null}

      <section className="dirBindingCard">
        <h2>工作区绑定</h2>
        <div className="dirBindingRow">
          <label>
            Casdoor 组织名
            <input value={bindingInput} onChange={(e) => setBindingInput(e.target.value)} placeholder="例如：edu-demo" />
          </label>
          <button
            className="dirButton"
            disabled={!bindingInput.trim()}
            onClick={() => void run(() => setDirectoryBindingApi(bindingInput.trim()), '已绑定')}
            type="button"
          >
            保存绑定
          </button>
        </div>
        <p className="dirHint">绑定后，本工作区的 Agent 部门/汇报线映射与成员目录都以该组织为准；千智库内不复制部门树。</p>
      </section>

      <section className="dirTreeCard">
        <h2>分组树</h2>
        {loading ? <p className="dirEmpty">正在加载分组树...</p> : null}
        {!loading && tree && tree.enabled === false ? (
          <div className="dirEmpty dirEmptyBlock">
            <Network size={30} />
            <strong>{tree.reason === 'workspace_not_bound' ? '工作区尚未绑定组织目录' : '目录功能未启用'}</strong>
            <span>{tree.reason === 'workspace_not_bound' ? '先在上方填写 Casdoor 组织名并保存绑定，分组树会自动拉取。' : '请检查服务端目录配置。'}</span>
          </div>
        ) : null}
        {!loading && tree?.enabled !== false && tree?.groups?.length === 0 ? (
          <div className="dirEmpty dirEmptyBlock">
            <Network size={30} />
            <strong>该组织暂无分组</strong>
            <span>点击下方「新建顶级分组」开始搭建组织结构。</span>
          </div>
        ) : null}
        {tree?.enabled !== false ? (
          <div className="dirGroupActions">
            <button
              className="dirButton dirButtonPrimary"
              onClick={() => setCreating({ parent: '', name: '', displayName: '' })}
              type="button"
            >
              <Plus size={15} /> 新建顶级分组
            </button>
          </div>
        ) : null}
        {sortedRoots.map((node) => renderNode(node, 0))}
      </section>

      {creating ? (
        <div className="dirMask" role="presentation" onClick={() => setCreating(null)}>
          <section className="dirForm" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="dirDialogHeader">
              <div>
                <h3>{creating.parent ? '新建子分组' : '新建顶级分组'}</h3>
                <p>{creating.parent ? `父分组：${creating.parent}` : '顶级分组直接挂在该 Casdoor 组织下。'}</p>
              </div>
              <button className="dirIconButton" aria-label="关闭" onClick={() => setCreating(null)} type="button"><X size={16} /></button>
            </div>
            <label>
              名称
              <input autoFocus value={creating.name} onChange={(e) => setCreating({ ...creating, name: e.target.value })} placeholder="例如：研发中心" />
            </label>
            <label>
              显示名
              <input
                value={creating.displayName}
                onChange={(e) => setCreating({ ...creating, displayName: e.target.value })}
                placeholder="可选，组织内展示名称"
              />
            </label>
            <div className="dirFormActions">
              <button className="dirButton" onClick={() => setCreating(null)} type="button">取消</button>
              <button
                className="dirButton dirButtonPrimary"
                disabled={!creating.name.trim()}
                onClick={() =>
                  void run(
                    () =>
                      createGroup({
                        name: creating.name,
                        displayName: creating.displayName,
                        parentId: creating.parent,
                      }),
                    '已创建',
                  ).then(() => setCreating(null))
                }
                type="button"
              >
                创建
              </button>
            </div>
          </section>
        </div>
      ) : null}
      {editing ? (
        <div className="dirMask" role="presentation" onClick={() => setEditing(null)}>
          <section className="dirForm" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="dirDialogHeader">
              <div>
                <h3>改名的显示名</h3>
                <p>分组「{editing.name}」在组织目录中的展示名称。</p>
              </div>
              <button className="dirIconButton" aria-label="关闭" onClick={() => setEditing(null)} type="button"><X size={16} /></button>
            </div>
            <label>
              显示名
              <input
                autoFocus
                value={editing.displayName}
                onChange={(e) => setEditing({ ...editing, displayName: e.target.value })}
              />
            </label>
            <div className="dirFormActions">
              <button className="dirButton" onClick={() => setEditing(null)} type="button">取消</button>
              <button
                className="dirButton dirButtonPrimary"
                onClick={() =>
                  void run(() => updateGroup({ name: editing.name, displayName: editing.displayName }), '已更新').then(
                    () => setEditing(null),
                  )
                }
                type="button"
              >
                保存
              </button>
            </div>
          </section>
        </div>
      ) : null}
      {member ? (
        <div className="dirMask" role="presentation" onClick={() => setMember(null)}>
          <section className="dirForm" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="dirDialogHeader">
              <div>
                <h3>设置成员归属</h3>
                <p>把成员加入分组「{member.group}」，归属变更会同步到 Casdoor。</p>
              </div>
              <button className="dirIconButton" aria-label="关闭" onClick={() => setMember(null)} type="button"><X size={16} /></button>
            </div>
            <label>
              成员用户名
              <input autoFocus value={member.userName} onChange={(e) => setMember({ ...member, userName: e.target.value })} placeholder="例如：zhangsan" />
            </label>
            <div className="dirFormActions">
              <button className="dirButton" onClick={() => setMember(null)} type="button">取消</button>
              <button
                className="dirButton dirButtonPrimary"
                disabled={!member.userName.trim()}
                onClick={() =>
                  void run(() => setMemberGroup(member.userName, member.group), '已设置').then(() => setMember(null))
                }
                type="button"
              >
                设置归属
              </button>
            </div>
          </section>
        </div>
      ) : null}
    </main>
  )
}
