import { useEffect, useState } from 'react'
import type { ModelCatalogSelectOption } from '@/components/ui/model-catalog-select'
import type { ToolOption } from '@/features/workflows/model/node-panel'
import { apiGet } from '@/lib/api'
import type { ModelCatalog } from '@/lib/model-catalog'

export function useLlmModels() {
  const [llmModelOptions, setLlmModelOptions] = useState<ModelCatalogSelectOption[]>([])
  const [modelCatalogError, setModelCatalogError] = useState('')

  useEffect(() => {
    let cancelled = false

    async function loadLlmModels() {
      try {
        const data = await apiGet<{ catalog?: ModelCatalog; error?: string }>('/model/catalog')
        if (!data.catalog)
          throw new Error(data.error || '读取模型配置失败')

        if (cancelled)
          return

        const options = data.catalog.providers.flatMap(provider =>
          provider.models
            .filter(model => model.type === 'llm' && model.enabled)
            .map(model => ({ model, provider })),
        )
        setLlmModelOptions(options)
        setModelCatalogError('')
      }
      catch (error) {
        if (cancelled)
          return
        setLlmModelOptions([])
        setModelCatalogError(error instanceof Error ? error.message : '读取模型配置失败')
      }
    }

    void loadLlmModels()
    return () => {
      cancelled = true
    }
  }, [])

  return { llmModelOptions, modelCatalogError }
}

export function useIntegrationTools() {
  const [dynamicTools, setDynamicTools] = useState<ToolOption[]>([])
  const [dynamicToolsError, setDynamicToolsError] = useState('')

  useEffect(() => {
    let cancelled = false

    async function loadIntegrationTools() {
      try {
        const data = await apiGet<{ tools?: Array<{ name: string; title: string; description: string; category: string; service?: string; params?: Record<string, unknown>; inputSchema?: { properties?: Record<string, { title?: string; description?: string; type?: string; items?: { type?: string }; enum?: unknown[]; default?: unknown }>; required?: string[] } }> }>('/agents/tools')
        if (cancelled) return
        const tools = (data.tools || [])
          .filter((tool) => tool.category === 'integration')
          .map((tool) => ({
            name: tool.name,
            label: tool.title || tool.name,
            desc: tool.description || '第三方应用动作',
            icon: tool.service === 'dingtalk' ? '钉' : tool.service === 'feishu' ? '飞' : 'G',
            group: `${tool.service} 集成`,
            inputSchema: tool.inputSchema,
            approval: tool.params?.approvalMode === 'always',
          }))
        setDynamicTools(tools)
        setDynamicToolsError('')
      } catch (error) {
        if (!cancelled) {
          setDynamicTools([])
          setDynamicToolsError(error instanceof Error ? error.message : '插件动作加载失败')
        }
      }
    }

    void loadIntegrationTools()
    return () => { cancelled = true }
  }, [])

  return { dynamicTools, dynamicToolsError }
}
