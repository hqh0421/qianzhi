'use client'

import { workflowPlugins } from '@/lib/plugins'

export function IntegrationsModule() {
  return (
    <section className="modulePage">
      <header><span>集成插件</span><h1>连接企业系统和外部服务</h1></header>
      <div className="pluginListPage">
        {workflowPlugins.map((plugin) => {
          const Icon = plugin.icon
          return (
            <article key={`integration-${plugin.type}`}>
              <span style={{ backgroundColor: plugin.accent }}><Icon size={18} /></span>
              <strong>{plugin.label}</strong>
              <p>{plugin.description}</p>
              <small>{plugin.group}</small>
            </article>
          )
        })}
      </div>
    </section>
  )
}
