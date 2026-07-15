import { ToastContainer } from '@/components/ui/toast-container'
import { IntegrationsHub } from '@/components/workspace/integrations-hub'
import './page.css'

export default function IntegrationsPage() {
  return (
    <>
      <IntegrationsHub workspaceId="default" />
      <ToastContainer />
    </>
  )
}
