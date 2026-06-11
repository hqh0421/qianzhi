import type { Agent, AgentInput, AgentRun } from './agents'
import { chatCompletionsUrl, ModelConfig } from './model-config'
import { runMockAgent } from './mock-runner'

type ChatCompletionResponse = {
  choices?: Array<{ message?: { content?: string } }>
  usage?: {
    prompt_tokens?: number
    completion_tokens?: number
    total_tokens?: number
  }
  error?: { message?: string }
}

export async function runConfiguredAgent(
  agent: Agent,
  input: AgentInput,
  modelConfig: ModelConfig
): Promise<AgentRun> {
  if (modelConfig.providerId === 'mock') {
    return runMockAgent(agent, input, modelConfig.model)
  }

  if (!modelConfig.apiKey.trim()) {
    throw new Error('当前模型配置缺少访问密钥，请先到模型配置页保存密钥。')
  }

  const startedAt = Date.now()
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 30000)

  try {
    const response = await fetch(chatCompletionsUrl(modelConfig.baseUrl), {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${modelConfig.apiKey.trim()}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        model: modelConfig.model,
        messages: [
          {
            role: 'system',
            content: buildSystemPrompt(agent)
          },
          {
            role: 'user',
            content: buildUserPrompt(input)
          }
        ],
        temperature: modelConfig.temperature,
        max_tokens: modelConfig.maxTokens,
        stream: false
      }),
      signal: controller.signal
    })

    const rawText = await response.text()
    const data = safeJson(rawText)

    if (!response.ok) {
      throw new Error(`模型服务返回 ${response.status}: ${extractError(rawText, data)}`)
    }

    const output = data.choices?.[0]?.message?.content?.trim()

    if (!output) {
      throw new Error('模型服务没有返回可用内容。')
    }

    return {
      id: `run_${Date.now()}`,
      agentId: agent.id,
      agentName: agent.name,
      input,
      output,
      status: 'succeeded',
      model: modelConfig.model,
      tokens: data.usage?.total_tokens ?? estimateTokens(input, output),
      costCents: 0,
      durationMs: Date.now() - startedAt,
      createdAt: new Date().toISOString()
    }
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') {
      throw new Error('模型调用超时：30秒内没有收到响应。')
    }
    throw error
  } finally {
    clearTimeout(timeout)
  }
}

function buildSystemPrompt(agent: Agent) {
  return [
    `你是千智平台的「${agent.name}」。`,
    `面向用户：${agent.audience}。`,
    `承诺：${agent.promise}`,
    '请直接输出可用结果，结构清晰，避免空泛解释。',
    '如果用户信息不足，请先基于已有信息给出可执行版本，并列出需要补充的信息。',
    '输出必须使用中文。'
  ].join('\n')
}

function buildUserPrompt(input: AgentInput) {
  return [
    `任务：${input.goal}`,
    `补充信息：${input.context || '暂无'}`,
    `输出风格：${input.tone || '默认'}`
  ].join('\n')
}

function safeJson(rawText: string): ChatCompletionResponse {
  try {
    return JSON.parse(rawText) as ChatCompletionResponse
  } catch {
    return {}
  }
}

function extractError(rawText: string, data: ChatCompletionResponse) {
  const message = data.error?.message || rawText
  return message.length > 500 ? `${message.slice(0, 500)}...` : message
}

function estimateTokens(input: AgentInput, output: string) {
  return Math.max(1, Math.ceil((input.goal.length + (input.context?.length ?? 0) + output.length) / 1.6))
}
