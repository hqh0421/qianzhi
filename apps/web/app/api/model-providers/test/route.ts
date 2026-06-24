import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { backendApiUrl } from '@/lib/api-config'

const testSchema = z.object({
  providerId: z.enum(['openai', 'anthropic', 'ollama']),
  modelType: z.enum(['llm', 'text-embedding', 'rerank']).optional().default('llm'),
  baseUrl: z.string().min(1),
  fullUrl: z.boolean().optional().default(false),
  model: z.string().min(1),
  apiKey: z.string().optional(),
  temperature: z.number().optional(),
  maxTokens: z.number().optional()
})

export async function POST(request: NextRequest) {
  const payload = await request.json().catch(() => null)
  const parsed = testSchema.safeParse(payload)

  if (!parsed.success) {
    return NextResponse.json({ error: '模型配置不完整。' }, { status: 400 })
  }

  const { providerId, modelType, baseUrl, fullUrl, model, apiKey, temperature, maxTokens } = parsed.data

  if (providerId !== 'ollama' && !apiKey?.trim()) {
    return NextResponse.json({ error: '真实模型服务需要填写访问密钥。' }, { status: 400 })
  }

  try {
    const response = await fetch(backendApiUrl('/model/providers/test'), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        providerId,
        modelType,
        baseUrl,
        fullUrl,
        model,
        apiKey: apiKey?.trim() || '',
        temperature: temperature ?? 0.7,
        maxTokens: maxTokens ?? 80000,
      }),
    })
    const data = await response.json()
    return NextResponse.json(data, { status: response.status })
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? `连接失败：${error.message}` : '连接失败：未知错误。' },
      { status: 502 },
    )
  }
}
