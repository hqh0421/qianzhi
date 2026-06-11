import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { chatCompletionsUrl } from '@/lib/model-config'

const testSchema = z.object({
  providerId: z.enum(['mock', 'deepseek', 'openai-compatible']),
  baseUrl: z.string().min(1),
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

  const { providerId, baseUrl, model, apiKey } = parsed.data

  if (providerId === 'mock') {
    return NextResponse.json({
      ok: true,
      message: '本地模拟可用。它不会请求外部模型。',
      checkedAt: new Date().toISOString()
    })
  }

  if (!apiKey?.trim()) {
    return NextResponse.json({ error: '真实模型服务需要填写访问密钥。' }, { status: 400 })
  }

  const startedAt = Date.now()
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 15000)

  try {
    const response = await fetch(chatCompletionsUrl(baseUrl), {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${apiKey.trim()}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        model,
        messages: [
          { role: 'system', content: '你是一个连接测试接口。' },
          { role: 'user', content: '请回复“正常”。' }
        ],
        temperature: 0,
        max_tokens: 8,
        stream: false
      }),
      signal: controller.signal
    })

    const text = await response.text()

    if (!response.ok) {
      return NextResponse.json(
        {
          error: `模型服务返回 ${response.status}: ${truncate(text)}`
        },
        { status: 502 }
      )
    }

    return NextResponse.json({
      ok: true,
      message: `真实连接成功，${model} 响应正常。耗时 ${Date.now() - startedAt}ms。`,
      checkedAt: new Date().toISOString()
    })
  } catch (error) {
    const message =
      error instanceof Error && error.name === 'AbortError'
        ? '连接超时，15 秒内没有收到模型服务响应。'
        : error instanceof Error
          ? `连接失败：${error.message}`
          : '连接失败：未知错误。'

    return NextResponse.json({ error: message }, { status: 502 })
  } finally {
    clearTimeout(timeout)
  }
}

function truncate(value: string) {
  return value.length > 500 ? `${value.slice(0, 500)}...` : value
}
