'use client'

/**
 * 公共 Markdown 渲染组件（参考 Dify/Sim AI 回复渲染）。
 * 所有 AI 输出场景复用此组件。
 */

import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import type { Plugin } from 'unified'

export function MarkdownRenderer({ content, remarkPlugins = [] }: { content: string; remarkPlugins?: Plugin[] }) {
  return (
    <div className="markdown-body">
      <Markdown
        remarkPlugins={[remarkGfm, ...remarkPlugins]}
        rehypePlugins={[rehypeHighlight]}
      >
        {content}
      </Markdown>
    </div>
  )
}
