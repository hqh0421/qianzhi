import fs from 'node:fs'
import path from 'node:path'

const root = process.cwd()
const techRoot = path.join(root, 'doc', 'tech')
const mapping = {
  'AGENT_ARCHITECTURE.md': 'agent/AGENT_ARCHITECTURE.md',
  'AGENT_FRAMEWORK_COMPARISON.md': 'agent/AGENT_FRAMEWORK_COMPARISON.md',
  'AGENT_HARNESS_ARCHITECTURE.md': 'agent/AGENT_HARNESS_ARCHITECTURE.md',
  'AGENT_TECH_IMPLEMENTATION.md': 'agent/AGENT_TECH_IMPLEMENTATION.md',
  'AI_AGENT_GENERATION_ARCHITECTURE.md': 'agent/AI_AGENT_GENERATION_ARCHITECTURE.md',
  'CONVERSATION_SYSTEM.md': 'agent/CONVERSATION_SYSTEM.md',
  'SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md': 'agent/SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md',
  'SUPER_AGENT_RPA_ARCHITECTURE.md': 'agent/SUPER_AGENT_RPA_ARCHITECTURE.md',
  'WORKFLOW_AS_TOOL_ARCHITECTURE.md': 'workflow/WORKFLOW_AS_TOOL_ARCHITECTURE.md',
  'WORKFLOW_EXECUTION_ENGINE.md': 'workflow/WORKFLOW_EXECUTION_ENGINE.md',
  'WORKFLOW_NODE_INPUT_CONTRACT.md': 'workflow/WORKFLOW_NODE_INPUT_CONTRACT.md',
  'WORKFLOW_SEARCH_NODE.md': 'workflow/WORKFLOW_SEARCH_NODE.md',
  'NODE_DEV_STANDARDS.md': 'workflow/NODE_DEV_STANDARDS.md',
  'NODE_ELEMENTS.md': 'workflow/NODE_ELEMENTS.md',
  'RAG_TECH_IMPLEMENTATION.md': 'knowledge/RAG_TECH_IMPLEMENTATION.md',
  'GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md': 'knowledge/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md',
  'backend-architecture.md': 'platform/backend-architecture.md',
  'CONFIGURATION_STRATEGY.md': 'platform/CONFIGURATION_STRATEGY.md',
  'FILE_SYSTEM_IMPLEMENTATION.md': 'platform/FILE_SYSTEM_IMPLEMENTATION.md',
  'LOGGING_ARCHITECTURE.md': 'platform/LOGGING_ARCHITECTURE.md',
  'PLATFORM_SECURITY_ARCHITECTURE.md': 'platform/PLATFORM_SECURITY_ARCHITECTURE.md',
  'SSE_TRANSPORT.md': 'platform/SSE_TRANSPORT.md',
  'TECH_STACK_SELECTION.md': 'platform/TECH_STACK_SELECTION.md',
  'USER_MANAGEMENT_REFERENCE.md': 'platform/USER_MANAGEMENT_REFERENCE.md',
  'DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md': 'integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md',
  'INTEGRATION_RESOURCE_PARAMETER_DESIGN.md': 'integrations/INTEGRATION_RESOURCE_PARAMETER_DESIGN.md',
  'NOTION_MCP_DINGTALK_USER_AUTH_POC.md': 'integrations/NOTION_MCP_DINGTALK_USER_AUTH_POC.md',
  'PLUGIN_INTEGRATION_ARCHITECTURE.md': 'integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md',
  'SAAS_CONNECTOR_ARCHITECTURE.md': 'integrations/SAAS_CONNECTOR_ARCHITECTURE.md',
  'THIRD_PARTY_APP_MARKETPLACE.md': 'integrations/THIRD_PARTY_APP_MARKETPLACE.md',
  'BUILTIN_SKILLS_ARCHITECTURE.md': 'skills/BUILTIN_SKILLS_ARCHITECTURE.md',
  'SKILL_RUNNER_ARCHITECTURE.md': 'skills/SKILL_RUNNER_ARCHITECTURE.md',
  'FRONTEND_ARCHITECTURE.md': 'frontend/FRONTEND_ARCHITECTURE.md',
}

for (const relative of new Set(Object.values(mapping).map(value => path.dirname(value)))) {
  fs.mkdirSync(path.join(techRoot, relative), { recursive: true })
}
for (const [name, destination] of Object.entries(mapping)) {
  const source = path.join(techRoot, name)
  const target = path.join(techRoot, destination)
  if (fs.existsSync(source)) {
    if (fs.existsSync(target)) throw new Error(`Target already exists: ${target}`)
    fs.renameSync(source, target)
  }
}

function markdownFiles(directory) {
  const result = []
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    if (['.git', 'node_modules', 'reference-projects', '.pytest_cache'].includes(entry.name)) continue
    const item = path.join(directory, entry.name)
    if (entry.isDirectory()) result.push(...markdownFiles(item))
    else if (entry.isFile() && entry.name.endsWith('.md')) result.push(item)
  }
  return result
}

const movedTargets = new Map(Object.entries(mapping).map(([name, destination]) => [name, path.join(techRoot, destination)]))
for (const file of markdownFiles(root)) {
  const original = fs.readFileSync(file, 'utf8')
  let content = original
  content = content.replace(/\]\(([^)\s]+)([^)]*)\)/g, (full, href, suffix) => {
    if (/^(?:https?:|mailto:|#)/i.test(href)) return full
    const cleanHref = href.split('#')[0]
    const fragment = href.includes('#') ? `#${href.split('#').slice(1).join('#')}` : ''
    const target = movedTargets.get(path.basename(cleanHref))
    if (!target) return full
    const relative = path.relative(path.dirname(file), target).split(path.sep).join('/')
    return `](${relative}${fragment}${suffix})`
  })
  for (const [name, destination] of Object.entries(mapping)) {
    content = content.replaceAll(`doc/tech/${name}`, `doc/tech/${destination}`)
  }
  if (content !== original) fs.writeFileSync(file, content, 'utf8')
}

for (const destination of Object.values(mapping)) {
  const file = path.join(techRoot, destination)
  const original = fs.readFileSync(file, 'utf8')
  let content = original
  if (!content.includes('文档元数据：')) {
    const metadata = `\n> 文档元数据：文档版本 1.0｜适用产品版本 V2｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)\n`
    const firstNewline = content.indexOf('\n')
    if (firstNewline < 0 || !content.startsWith('# ')) throw new Error(`Missing H1: ${file}`)
    content = `${content.slice(0, firstNewline + 1)}${metadata}${content.slice(firstNewline + 1)}`
  }
  content = content
    .replaceAll('](../prd/', '](../../prd/')
    .replaceAll('](../progress/', '](../../progress/')
    .replaceAll('](../reference/', '](../../reference/')
    .replaceAll('](../CODE_SYNC_BASELINE.md', '](../../CODE_SYNC_BASELINE.md')
    .replaceAll('](../../frontend/', '](../../../frontend/')
    .replaceAll('](../../backend/', '](../../../backend/')
  if (content !== original) fs.writeFileSync(file, content, 'utf8')
}

function metadataFor(file) {
  const relative = path.relative(path.join(root, 'doc'), file).split(path.sep).join('/')
  if (relative.startsWith('prd/v1/') || relative === 'prd/v1.md') {
    return { product: 'V1', status: '已封板' }
  }
  if (relative.startsWith('prd/v2/') || relative.startsWith('progress/')) {
    return { product: 'V2', status: '当前维护' }
  }
  if (relative.startsWith('acceptance/')) {
    return { product: 'V1', status: '历史验收记录' }
  }
  if (relative.startsWith('reference/')) {
    return { product: '跨版本', status: '参考资料' }
  }
  if (relative.startsWith('product/.ompm/')) {
    return { product: 'V2', status: '内部产品记忆' }
  }
  if (relative.startsWith('product/')) {
    return { product: 'V2', status: '研究资料' }
  }
  if (relative.startsWith('prd/')) {
    return { product: '跨版本', status: '当前维护' }
  }
  return { product: '跨版本', status: relative === 'README.md' ? '规范性总入口' : '当前维护' }
}

for (const file of markdownFiles(path.join(root, 'doc'))) {
  const original = fs.readFileSync(file, 'utf8')
  if (original.includes('文档元数据：')) continue
  const firstNewline = original.indexOf('\n')
  if (firstNewline < 0 || !original.startsWith('# ')) throw new Error(`Missing H1: ${file}`)
  const { product, status } = metadataFor(file)
  const docEntry = path.relative(path.dirname(file), path.join(root, 'doc', 'README.md')).split(path.sep).join('/')
  const metadata = `\n> 文档元数据：文档版本 1.0｜适用产品版本 ${product}｜状态 ${status}｜更新时间 2026-09-02｜上级入口 [文档总入口](${docEntry})\n`
  const content = `${original.slice(0, firstNewline + 1)}${metadata}${original.slice(firstNewline + 1)}`
  fs.writeFileSync(file, content, 'utf8')
}
