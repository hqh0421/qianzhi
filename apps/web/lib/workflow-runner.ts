import { chatCompletionsUrl, ModelConfig } from './model-config'
import type { WorkflowDefinition, WorkflowNode, WorkflowRun } from './workflows'

type ChatResponse = {
  choices?: Array<{ message?: { content?: string } }>
  usage?: { total_tokens?: number }
  error?: { message?: string }
}

export async function runWorkflow(
  workflow: WorkflowDefinition,
  input: string,
  modelConfig: ModelConfig
): Promise<WorkflowRun> {
  const startedAt = Date.now()
  const orderedNodes = orderNodes(workflow)
  const stepOutputs = new Map<string, string>()
  const steps: WorkflowRun['steps'] = []
  let totalTokens = 0

  for (const node of orderedNodes) {
    const upstream = workflow.edges
      .filter((edge) => edge.target === node.id)
      .map((edge) => stepOutputs.get(edge.source))
      .filter(Boolean)
      .join('\n\n')

    const output = await executeNode(node, input, upstream, workflow, modelConfig)
    stepOutputs.set(node.id, output)
    steps.push({
      nodeId: node.id,
      title: node.title,
      type: node.type,
      status: 'succeeded',
      output
    })
    totalTokens += Math.ceil(output.length / 1.6)
  }

  const finalOutput = stepOutputs.get(orderedNodes[orderedNodes.length - 1]?.id || '') || ''

  return {
    id: `wfr_${Date.now()}`,
    workflowId: workflow.id,
    workflowName: workflow.name,
    status: 'succeeded',
    input,
    output: finalOutput,
    steps,
    model: modelConfig.model,
    tokens: totalTokens,
    durationMs: Date.now() - startedAt,
    createdAt: new Date().toISOString()
  }
}

async function executeNode(
  node: WorkflowNode,
  userInput: string,
  upstream: string,
  workflow: WorkflowDefinition,
  modelConfig: ModelConfig
) {
  if (node.type === 'trigger' || node.type === 'schedule' || node.type === 'webhook') {
    return `收到用户输入：${userInput}`
  }

  if (node.type === 'input') {
    return [`任务：${userInput}`, upstream ? `上游信息：${upstream}` : '', `工作流：${workflow.name}`]
      .filter(Boolean)
      .join('\n')
  }

  if (node.type === 'transform' || node.type === 'code') {
    return [`${node.title}：`, upstream || userInput, node.config.template || '已完成结构整理。'].join('\n')
  }

  if (node.type === 'condition') {
    return [`${node.title}：条件检查通过。`, upstream || userInput].join('\n')
  }

  if (node.type === 'http') {
    return [`${node.title}：接口请求节点已完成模拟请求。`, upstream || userInput, '生产版将接入真实地址、鉴权和重试策略。'].join('\n')
  }

  if (node.type === 'knowledge') {
    return [`${node.title}：已完成知识检索模拟。`, '生产版将接入知识库索引和召回结果。', upstream || userInput].join('\n')
  }

  if (node.type === 'tool') {
    return [`${node.title}：工具调用已完成。`, '生产版将接入平台工具和协议工具注册表。', upstream || userInput].join('\n')
  }

  if (node.type === 'email') {
    return [`${node.title}：邮件节点已准备发送内容。`, upstream || userInput].join('\n')
  }

  if (node.type === 'output') {
    return upstream || userInput
  }

  if (modelConfig.providerId === 'mock') {
    return [
      `## ${node.title}`,
      node.description,
      '',
      `基于输入「${userInput}」生成结果：`,
      upstream || '暂无上游内容',
      '',
      node.config.prompt || '请输出结构化结果。'
    ].join('\n')
  }

  if (!modelConfig.apiKey.trim()) {
    throw new Error('当前模型配置缺少访问密钥，请先到模型配置页保存密钥。')
  }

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
            `你正在执行千智工作流节点「${node.title}」。`,
            `节点说明：${node.description}`,
            node.config.prompt ? `节点指令：${node.config.prompt}` : '',
            '请只输出该节点的执行结果，使用中文，结构清晰。'
          ]
            .filter(Boolean)
            .join('\n')
        },
        {
          role: 'user',
          content: [`用户输入：${userInput}`, upstream ? `上游节点输出：${upstream}` : ''].filter(Boolean).join('\n\n')
        }
      ],
      temperature: modelConfig.temperature,
      max_tokens: modelConfig.maxTokens,
      stream: false
    })
  })

  const text = await response.text()
  const data = safeJson(text)

  if (!response.ok) {
    throw new Error(`模型服务返回 ${response.status}: ${data.error?.message || text}`)
  }

  return data.choices?.[0]?.message?.content?.trim() || '模型没有返回可用内容。'
}

function orderNodes(workflow: WorkflowDefinition) {
  const result: WorkflowNode[] = []
  const visited = new Set<string>()
  const byId = new Map(workflow.nodes.map((node) => [node.id, node]))

  function visit(nodeId: string) {
    if (visited.has(nodeId)) return
    const node = byId.get(nodeId)
    if (!node) return
    visited.add(nodeId)
    result.push(node)
    workflow.edges.filter((edge) => edge.source === nodeId).forEach((edge) => visit(edge.target))
  }

  const starters = workflow.nodes.filter(
    (node) => node.type === 'trigger' || node.type === 'schedule' || node.type === 'webhook'
  )
  ;(starters.length ? starters : workflow.nodes.slice(0, 1)).forEach((node) => visit(node.id))
  workflow.nodes.forEach((node) => visit(node.id))
  return result
}

function safeJson(rawText: string): ChatResponse {
  try {
    return JSON.parse(rawText) as ChatResponse
  } catch {
    return {}
  }
}
