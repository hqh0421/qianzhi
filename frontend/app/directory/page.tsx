'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { useAuth } from '@/components/auth/auth-boundary'
import { ChevronRight, Network, RefreshCcw } from 'lucide-react'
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
      <div className="dirRow" style={{ paddingLeft: depth * 20 }}>
        <span className="dirName">{node.displayName || node.name}</span>
        <span className="dirMeta">{node.name}</span>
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
          className="dirBtn"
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
      {node.children.map((child) => renderNode(child, depth + 1))}
    </div>
  )

  const sortedRoots = useMemo(() => {
    const groups = tree?.groups ?? []
    const roots: DirectoryGroup[] = groups.filter(
      (g) => !g.parentId || !groups.some((p) => p.name === g.parentId),
    )
    return buildTree(roots.length ? roots : groups)
  }, [tree])

  return (
    <main className="dirResourcePage">
      <div className="dirTopBreadcrumb">
        <Link href="/">
          工作台
        </Link>
        <ChevronRight size={14} />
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
        {loading ? <p className="dirEmpty">加载中...</p> : null}
        {!loading && tree && tree.enabled === false ? (
          <p className="dirEmpty">
            {tree.reason === 'workspace_not_bound' ? '工作区尚未绑定组织目录——先在上方保存绑定。' : '目录功能未启用。'}
          </p>
        ) : null}
        {!loading && tree?.groups?.length === 0 ? <p className="dirEmpty">该组织暂无分组——在下方新建。</p> : null}
        <div className="dirGroupActions">
          <button
            className="dirButton dirButtonPrimary"
            onClick={() => setCreating({ parent: '', name: '', displayName: '' })}
            type="button"
          >
            + 新建顶级分组
          </button>
        </div>
        {sortedRoots.map((node) => renderNode(node, 0))}
      </section>

      {creating ? (
        <div className="dirMask" role="presentation" onClick={() => setCreating(null)}>
          <section className="dirForm" role="dialog" onClick={(e) => e.stopPropagation()}>
            <h3>{creating.parent ? `新建子分组（父：${creating.parent}）` : '新建顶级分组'}</h3>
            <label>
              名称
              <input value={creating.name} onChange={(e) => setCreating({ ...creating, name: e.target.value })} />
            </label>
            <label>
              显示名
              <input
                value={creating.displayName}
                onChange={(e) => setCreating({ ...creating, displayName: e.target.value })}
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
          <section className="dirForm" role="dialog" onClick={(e) => e.stopPropagation()}>
            <h3>改名（{editing.name}）</h3>
            <label>
              显示名
              <input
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
          <section className="dirForm" role="dialog" onClick={(e) => e.stopPropagation()}>
            <h3>成员归属（分组：{member.group}）</h3>
            <label>
              成员用户名
              <input value={member.userName} onChange={(e) => setMember({ ...member, userName: e.target.value })} />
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
