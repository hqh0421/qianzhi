'use client'

import { getWorkflowPlugin, workflowPlugins } from '@/lib/plugins'
import type { WorkflowNodeType } from '@/lib/workflows'

export function PluginToolbar({ onAddNode }: { onAddNode: (type: WorkflowNodeType) => void }) {
  const groups = Array.from(new Set(workflowPlugins.map((plugin) => plugin.group)))

  return (
    <div className="pluginToolbar">
      {groups.map((group) => {
        const groupPlugins = workflowPlugins.filter((plugin) => plugin.group === group)
        return (
          <div key={group} className="pluginGroup">
            <small>{group}</small>
            <div className="pluginItems">
              {groupPlugins.map((plugin) => {
                const Icon = plugin.icon
                return (
                  <button key={plugin.type} onClick={() => onAddNode(plugin.type)} title={plugin.description} type="button">
                    <span style={{ backgroundColor: plugin.accent }}><Icon size={14} /></span>
                    <span>{plugin.label}</span>
                  </button>
                )
              })}
            </div>
          </div>
        )
      })}
    </div>
  )
}
