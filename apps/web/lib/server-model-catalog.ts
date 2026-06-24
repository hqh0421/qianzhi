import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { cloneDefaultModelCatalog, mergeModelCatalog, ModelCatalog } from './model-catalog'

const configDir = path.join(process.cwd(), '..', '..', 'data')
const catalogPath = path.join(configDir, 'model-catalog.json')

export async function readModelCatalog(): Promise<ModelCatalog> {
  try {
    const raw = await readFile(catalogPath, 'utf8')
    return mergeModelCatalog(JSON.parse(raw))
  }
  catch {
    return cloneDefaultModelCatalog()
  }
}

export async function writeModelCatalog(catalog: ModelCatalog) {
  await mkdir(configDir, { recursive: true })
  const nextCatalog = {
    ...mergeModelCatalog(catalog),
    updatedAt: new Date().toISOString(),
  }
  await writeFile(catalogPath, JSON.stringify(nextCatalog, null, 2), 'utf8')
  return nextCatalog
}
