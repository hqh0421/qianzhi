'use client'

import { Plus, RefreshCw } from 'lucide-react'

export function RegistrySection({
  title,
  description,
  count,
  onCreate,
  onRefresh,
  children,
}: {
  title: string
  description: string
  count: number
  onCreate?: () => void
  onRefresh: () => void
  children: React.ReactNode
}) {
  return (
    <section className="registrySection">
      <header className="registrySectionHeader">
        <div>
          <span>{title}</span>
          <strong>{description}</strong>
          <small>{count} 条配置</small>
        </div>
        <div className="registrySectionActions">
          <button className="ghostButton" onClick={onRefresh} type="button">
            <RefreshCw size={15} />
            刷新
          </button>
          {onCreate ? (
            <button className="primaryButton" onClick={onCreate} type="button">
              <Plus size={15} />
              新建
            </button>
          ) : null}
        </div>
      </header>
      {children}
    </section>
  )
}
