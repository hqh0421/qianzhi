import fs from 'node:fs'
import path from 'node:path'

const root = process.cwd()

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

const broken = []
const metadataErrors = []
for (const file of markdownFiles(path.join(root, 'docs'))) {
  const content = fs.readFileSync(file, 'utf8')
  if (!content.startsWith('# ')) metadataErrors.push(`${path.relative(root, file)} -> 缺少一级标题`)
  if (!content.includes('文档元数据：')) metadataErrors.push(`${path.relative(root, file)} -> 缺少文档元数据`)
  for (const field of ['文档版本 ', '适用产品版本 ', '状态 ', '更新时间 ', '上级入口 ']) {
    if (!content.includes(field)) metadataErrors.push(`${path.relative(root, file)} -> 元数据缺少 ${field.trim()}`)
  }
  for (const match of content.matchAll(/\]\(([^)]+)\)/g)) {
    let href = match[1].trim().replace(/^<|>$/g, '')
    if (!href || /^(?:https?:|mailto:|#|data:)/i.test(href)) continue
    href = decodeURIComponent(href.split('#')[0].split(' "')[0])
    if (!href) continue
    const target = path.resolve(path.dirname(file), href)
    if (!fs.existsSync(target)) broken.push(`${path.relative(root, file)} -> ${match[1]}`)
  }
}

if (broken.length || metadataErrors.length) {
  console.error([...metadataErrors, ...broken].join('\n'))
  process.exit(1)
}
console.log('Markdown metadata and local links: OK')
