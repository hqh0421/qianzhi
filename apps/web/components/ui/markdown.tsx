'use client'

/**
 * 公共 Markdown 渲染组件（参考 Dify/Sim AI 回复渲染）。
 * 所有 AI 输出场景复用此组件。
 */

import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import type { Plugin } from 'unified'

function normalizeStreamContent(content: string) {
  return content
    .split(/(```[\s\S]*?```)/g)
    .map((part, index) => (index % 2 ? part : part.replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n')))
    .join('')
    .trim()
}

export function MarkdownRenderer({ content, remarkPlugins = [] }: { content: string; remarkPlugins?: Plugin[] }) {
  return (
    <div className="markdown-body">
      <Markdown
        remarkPlugins={[remarkGfm, ...remarkPlugins]}
        rehypePlugins={[rehypeHighlight]}
      >
        {normalizeStreamContent(content)}
      </Markdown>
    </div>
  )
}
