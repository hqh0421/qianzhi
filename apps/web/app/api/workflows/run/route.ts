import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { readModelConfig } from '@/lib/server-model-config'
import { getWorkflow } from '@/lib/server-workflows'
import { runWorkflow } from '@/lib/workflow-runner'
import type { WorkflowDefinition } from '@/lib/workflows'

export const runtime = 'nodejs'

const runSchema = z.object({
  workflowId: z.string().optional(),
  workflow: z.custom<WorkflowDefinition>().optional(),
  input: z.string().min(2)
})

export async function POST(request: NextRequest) {
  const payload = await request.json().catch(() => null)
  const parsed = runSchema.safeParse(payload)

  if (!parsed.success) {
    return NextResponse.json({ error: '工作流运行参数不完整。' }, { status: 400 })
  }

  const workflow = parsed.data.workflow || (parsed.data.workflowId ? await getWorkflow(parsed.data.workflowId) : null)

  if (!workflow) {
    return NextResponse.json({ error: '未找到工作流。' }, { status: 404 })
  }

  try {
    const modelConfig = await readModelConfig()
    const run = await runWorkflow(workflow, parsed.data.input, modelConfig)
    return NextResponse.json({ run })
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : '工作流运行失败。' },
      { status: 502 }
    )
  }
}
