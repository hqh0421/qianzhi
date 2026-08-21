'use client'

import { useEffect, useState } from 'react'
import { ToastContainer } from '@/components/ui/toast-container'
import { IntegrationsHub } from '@/features/integrations/components/integrations-hub'
import './page.css'

export default function IntegrationsPage() {
  const [workspaceId, setWorkspaceId] = useState<string | null>(null)

  useEffect(() => {
    setWorkspaceId(localStorage.getItem('qianzhi_workspace_id') || 'default')
  }, [])

  return (
    <>
      {workspaceId ? <IntegrationsHub workspaceId={workspaceId} /> : null}
      <ToastContainer />
    </>
  )
}
