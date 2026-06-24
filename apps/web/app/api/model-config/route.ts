import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { readModelConfig, writeModelConfig } from '@/lib/server-model-config'

export const runtime = 'nodejs'

const configSchema = z.object({
  providerId: z.enum(['mock', 'deepseek', 'openai-compatible']),
  baseUrl: z.string().min(1),
  model: z.string().min(1),
  apiKey: z.string().optional().default(''),
  temperature: z.number().min(0).max(2),
  maxTokens: z.number().min(1).max(128000)
})

export async function GET() {
  const config = await readModelConfig()
  return NextResponse.json({ config })
}

export async function POST(request: NextRequest) {
  const payload = await request.json().catch(() => null)
  const parsed = configSchema.safeParse(payload)

  if (!parsed.success) {
    return NextResponse.json(
      { error: '模型配置不完整或参数超出范围。', issues: parsed.error.flatten() },
      { status: 400 }
    )
  }

  const config = await writeModelConfig(parsed.data)
  return NextResponse.json({ ok: true, config })
}
