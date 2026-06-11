import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { getAgent } from '@/lib/agents'
import { runConfiguredAgent } from '@/lib/model-runner'
import { readModelConfig } from '@/lib/server-model-config'

const runSchema = z.object({
  agentId: z.string().min(1),
  input: z.object({
    goal: z.string().min(2, '请至少输入2个字'),
    context: z.string().optional(),
    tone: z.string().optional()
  })
})

export async function POST(request: NextRequest) {
  const payload = await request.json().catch(() => null)
  const parsed = runSchema.safeParse(payload)

  if (!parsed.success) {
    return NextResponse.json(
      { error: '输入不完整，请检查Agent和任务描述。', issues: parsed.error.flatten() },
      { status: 400 }
    )
  }

  const agent = getAgent(parsed.data.agentId)

  if (!agent) {
    return NextResponse.json({ error: '未找到这个Agent。' }, { status: 404 })
  }

  try {
    const modelConfig = await readModelConfig()
    const run = await runConfiguredAgent(agent, parsed.data.input, modelConfig)

    return NextResponse.json({ run })
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : 'Agent运行失败。' },
      { status: 502 }
    )
  }
}
