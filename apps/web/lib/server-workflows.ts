import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import type { WorkflowDefinition } from './workflows'

const dataDir = path.join(process.cwd(), '..', '..', 'data')
const workflowsPath = path.join(dataDir, 'workflows.json')

export async function readWorkflows(): Promise<WorkflowDefinition[]> {
  try {
    const raw = await readFile(workflowsPath, 'utf8')
    return JSON.parse(raw) as WorkflowDefinition[]
  } catch {
    return []
  }
}

export async function writeWorkflows(workflows: WorkflowDefinition[]) {
  await mkdir(dataDir, { recursive: true })
  await writeFile(workflowsPath, JSON.stringify(workflows, null, 2), 'utf8')
}

export async function saveWorkflow(workflow: WorkflowDefinition) {
  const workflows = await readWorkflows()
  const next = [workflow, ...workflows.filter((item) => item.id !== workflow.id)].slice(0, 50)
  await writeWorkflows(next)
  return workflow
}

export async function getWorkflow(workflowId: string) {
  const workflows = await readWorkflows()
  return workflows.find((workflow) => workflow.id === workflowId)
}
