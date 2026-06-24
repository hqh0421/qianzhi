import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { backendApiUrl } from '@/lib/api-config'

export const runtime = 'nodejs'

const modelTypeSchema = z.enum(['llm', 'text-embedding', 'rerank'])

const modelSchema = z.object({
  id: z.string().min(1),
  name: z.string().min(1),
  type: modelTypeSchema,
  modelId: z.string().min(1),
  baseUrl: z.string(),
  fullUrl: z.boolean().nullable().optional(),
  apiKey: z.string(),
  temperature: z.number().min(0).max(2).default(0.7),
  maxTokens: z.number().min(1).max(128000).default(80000),
  contextWindow: z.number().min(1).max(10000000).default(128000),
  thinkingMode: z.boolean().default(false),
  enabled: z.boolean(),
  createdAt: z.string().min(1),
})

const providerSchema = z.object({
  id: z.enum(['openai', 'anthropic', 'ollama']),
  name: z.string().min(1),
  description: z.string().min(1),
  shortLabel: z.string().min(1),
  vendor: z.string().min(1),
  supportedTypes: z.array(modelTypeSchema).min(1),
  credentialBaseUrl: z.string().min(1),
  credentialFullUrl: z.boolean().optional().default(false),
  credentialApiKey: z.string(),
  docsUrl: z.string().min(1),
  models: z.array(modelSchema),
})

const catalogSchema = z.object({
  providers: z.array(providerSchema),
  updatedAt: z.string().optional().default(''),
})

export async function GET() {
  try {
    const response = await fetch(backendApiUrl('/model/catalog'), { cache: 'no-store' })
    const data = await response.json()
    return NextResponse.json(data, { status: response.status })
  }
  catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : '读取模型目录失败。' },
      { status: 502 },
    )
  }
}

export async function PUT(request: NextRequest) {
  const payload = await request.json().catch(() => null)
  const parsed = catalogSchema.safeParse(payload)

  if (!parsed.success) {
    return NextResponse.json(
      { error: '模型供应商配置格式不正确。', issues: parsed.error.flatten() },
      { status: 400 },
    )
  }

  try {
    const response = await fetch(backendApiUrl('/model/catalog'), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(parsed.data),
    })
    const data = await response.json()
    return NextResponse.json(data, { status: response.status })
  }
  catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : '保存模型目录失败。' },
      { status: 502 },
    )
  }
}
