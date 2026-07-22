import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'

const repositoryRoot = resolve(import.meta.dirname, '..')
const sourcePath = resolve(repositoryRoot, 'reference-projects/ragflow/conf/llm_factories.json')
const outputPath = resolve(repositoryRoot, 'apps/web/public/ragflow/model-catalog.json')

const typeMap = {
  chat: 'llm',
  embedding: 'text-embedding',
  rerank: 'rerank',
}

const source = JSON.parse(await readFile(sourcePath, 'utf8'))
const providers = source.factory_llm_infos.map((factory) => {
  const seen = new Set()
  const models = []

  for (const model of factory.llm || []) {
    const sourceTypes = Array.isArray(model.model_type) ? model.model_type : [model.model_type]
    for (const sourceType of sourceTypes) {
      const type = typeMap[sourceType]
      if (!type || !model.llm_name)
        continue
      const key = `${type}:${model.llm_name}`
      if (seen.has(key))
        continue
      seen.add(key)

      const contextWindow = Math.min(Math.max(Number(model.max_tokens) || 128000, 1), 10000000)
      models.push({
        name: model.llm_name,
        type,
        contextWindow,
        maxTokens: Math.min(contextWindow, 12000),
        thinkingMode: Boolean(model.thinking?.default_value),
        tools: Boolean(model.is_tools),
      })
    }
  }

  return {
    name: factory.name,
    models,
  }
})

const catalog = {
  source: 'reference-projects/ragflow/conf/llm_factories.json',
  modelTypes: Object.values(typeMap),
  providers,
}

await mkdir(dirname(outputPath), { recursive: true })
await writeFile(outputPath, `${JSON.stringify(catalog)}\n`, 'utf8')
console.log(`Synced ${providers.length} RAGFlow providers and ${providers.reduce((total, item) => total + item.models.length, 0)} model presets.`)
