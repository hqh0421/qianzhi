import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { defaultModelConfig, ModelConfig } from './model-config'

const configDir = path.join(process.cwd(), '..', '..', 'data')
const configPath = path.join(configDir, 'model-config.json')

export async function readModelConfig(): Promise<ModelConfig> {
  try {
    const raw = await readFile(configPath, 'utf8')
    return { ...defaultModelConfig, ...JSON.parse(raw) }
  } catch {
    return defaultModelConfig
  }
}

export async function writeModelConfig(config: ModelConfig) {
  await mkdir(configDir, { recursive: true })
  await writeFile(configPath, JSON.stringify(config, null, 2), 'utf8')
  return config
}
