import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { readModelConfig } from '@/lib/server-model-config'
import { saveWorkflow } from '@/lib/server-workflows'
import { generateWorkflow } from '@/lib/workflow-generator'

export const runtime = 'nodejs'

const generateSchema = z.object({
  prompt: z.string().min(4)
})

export async function POST(request: NextRequest) {
  const payload = await request.json().catch(() => null)
  const parsed = generateSchema.safeParse(payload)

  if (!parsed.success) {
    return NextResponse.json({ error: '请描述你想创建的工作流。' }, { status: 400 })
  }

  const modelConfig = await readModelConfig()
  const workflow = await generateWorkflow(parsed.data.prompt, modelConfig)
  await saveWorkflow(workflow)

  return NextResponse.json({ workflow })
}
