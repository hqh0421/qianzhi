import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const frontendRoot = resolve(import.meta.dirname, '..')
const apiConfig = readFileSync(resolve(frontendRoot, 'lib/api-config.ts'), 'utf8')

assert.match(
  apiConfig,
  /explicitBackendOrigin\s*\|\|\s*\([\s\S]*isProductionBrowser\s*\?\s*window\.location\.origin\s*:\s*DEFAULT_BACKEND_ORIGIN/,
  'directStreamApiUrl must use FastAPI localhost in development and may use window origin only in production',
)

const streamClients = [
  'hooks/use-agent-chat-stream.ts',
  'hooks/use-generate-stream.ts',
  'hooks/use-workflow-stream.ts',
]

for (const relativePath of streamClients) {
  const source = readFileSync(resolve(frontendRoot, relativePath), 'utf8')
  assert.match(source, /directStreamApiUrl\(/, `${relativePath} must call directStreamApiUrl()`)
  assert.doesNotMatch(
    source,
    /fetch\(\s*['"`]\/api\/v1\//,
    `${relativePath} must not send a stream through a same-origin Next.js API path`,
  )
}

console.log('SSE transport guard passed: browser stream clients bypass Next.js.')
