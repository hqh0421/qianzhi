import { chatCompletionsUrl, ModelConfig } from './model-config'
import { createFallbackWorkflow, WorkflowDefinition } from './workflows'

type ChatResponse = {
  choices?: Array<{ message?: { content?: string } }>
}

export async function generateWorkflow(prompt: string, modelConfig: ModelConfig) {
  if (modelConfig.providerId === 'mock' || !modelConfig.apiKey.trim()) {
    return createFallbackWorkflow(prompt)
  }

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
            content: [
              '你是千智平台的工作流生成器。',
              '根据用户需求生成一个简单、可执行的工作流 JSON。',
              '只输出 JSON，不要 markdown，不要解释。',
              'JSON 字段：name, description, nodes, edges。',
              'nodes 每项字段：id, type, title, description, config, position。',
              'type 只能是 trigger, schedule, webhook, input, llm, tool, http, code, knowledge, condition, email, transform, output。',
              'edges 每项字段：id, source, target。',
              '至少包含一个触发节点、一个处理节点、一个输出节点。',
              '如果用户提到定时、邮件、API、知识库、条件判断，请优先使用对应节点。'
            ].join('\n')
          },
          {
            role: 'user',
            content: `用户需求：${prompt}`
          }
        ],
        temperature: 0.2,
        max_tokens: 1800,
        stream: false
      }),
      signal: controller.signal
    })

    const text = await response.text()

    if (!response.ok) {
      return createFallbackWorkflow(prompt)
    }

    const data = JSON.parse(text) as ChatResponse
    const content = data.choices?.[0]?.message?.content
    const workflow = parseWorkflowJson(content || '', prompt)
    return workflow || createFallbackWorkflow(prompt)
  } catch {
    return createFallbackWorkflow(prompt)
  } finally {
    clearTimeout(timeout)
  }
}

function parseWorkflowJson(content: string, prompt: string): WorkflowDefinition | null {
  try {
    const cleaned = content.replace(/^```json\s*/i, '').replace(/```$/i, '').trim()
    const parsed = JSON.parse(cleaned) as Partial<WorkflowDefinition>
    const now = new Date().toISOString()

    if (!parsed.name || !Array.isArray(parsed.nodes) || !Array.isArray(parsed.edges)) {
      return null
    }

    return {
      id: `wf_${Date.now()}`,
      name: parsed.name,
      description: parsed.description || `根据自然语言需求生成：${prompt}`,
      prompt,
      nodes: parsed.nodes,
      edges: parsed.edges,
      createdAt: now,
      updatedAt: now
    }
  } catch {
    return null
  }
}
