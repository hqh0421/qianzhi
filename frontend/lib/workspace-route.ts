export type WorkspaceModule = 'workflow' | 'logs' | 'chat'

export function conversationPath(conversationId: string) {
  return `/conversations/${encodeURIComponent(conversationId)}`
}

export function workflowPath(workflowId: string) {
  return `/workflows/${encodeURIComponent(workflowId)}`
}

export function logPath(runId: string) {
  return `/logs/${encodeURIComponent(runId)}`
}

export function routeRecordId(pathname: string, resource: 'conversations' | 'workflows' | 'logs') {
  const match = pathname.match(new RegExp(`^/${resource}/([^/]+)/?$`))
  if (!match) return null
  try {
    return decodeURIComponent(match[1])
  } catch {
    return null
  }
}

export function pushWorkspaceRecordPath(path: string) {
  if (window.location.pathname === path && !window.location.search) return
  window.history.pushState({}, '', path)
}
