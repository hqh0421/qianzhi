// 文件类型判定自检：真实转译并执行 files.ts 的纯函数，验证 Office mime 不再误判。
// 运行：npm run test:file-kind
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import vm from 'node:vm'
import ts from 'typescript'

const frontendRoot = resolve(import.meta.dirname, '..')
const source = readFileSync(resolve(frontendRoot, 'features/files/model/files.ts'), 'utf8')
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText

const sandbox = { exports: {} }
sandbox.module = { exports: sandbox.exports }
vm.runInNewContext(compiled, sandbox)
const { getFileKind, isEditable, isPreviewableFile } = sandbox.exports

const file = (name, mime_type) => ({ name, mime_type, metadata: {} })

const officeCases = [
  file('教案.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
  file('课件.pptx', 'application/vnd.openxmlformats-officedocument.presentationml.presentation'),
  file('表格.xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
  file('旧版.doc', 'application/msword'),
]

for (const item of officeCases) {
  assert.equal(getFileKind(item), 'document', `${item.name} 不应误判为 data`)
  assert.equal(isEditable(item), false, `${item.name} 不应出编辑按钮`)
  assert.equal(isPreviewableFile(item), false, `${item.name} 不走内嵌预览`)
}

// 后缀兜底：通用二进制 mime + Office 后缀时同样不能误判
assert.equal(getFileKind(file('方案.PPTX', 'application/octet-stream')), 'document')
assert.equal(isEditable(file('方案.pptx', 'application/octet-stream')), false)

// 普通文本 / XML 不应被误伤
assert.equal(getFileKind(file('data.xml', 'application/xml')), 'data')
assert.equal(isEditable(file('data.xml', 'application/xml')), true)
assert.equal(getFileKind(file('notes.md', 'text/markdown')), 'document')
assert.equal(isEditable(file('notes.md', 'text/markdown')), true)
assert.equal(isPreviewableFile(file('notes.md', 'text/markdown')), true)
assert.equal(isPreviewableFile(file('cover.png', 'image/png')), true)
assert.equal(isPreviewableFile(file('paper.pdf', 'application/pdf')), true)

console.log('File kind guard passed: Office mime classified as document, non-editable, non-inline.')
