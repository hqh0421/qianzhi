'use client'

import { LogsModule } from '@/components/workspace/logs-module'
import '../page.css'

export default function LogsPage() {
  return <LogsModule workflowRun={null} workflowRuns={[]} agentRuns={[]} />
}
