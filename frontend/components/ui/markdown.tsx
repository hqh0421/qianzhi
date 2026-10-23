'use client'

/**
 * 公共 Markdown 渲染组件（参考 Dify/Sim AI 回复渲染）。
 * 所有 AI 输出场景复用此组件。
 */

import { useRef, useState, type ReactNode } from 'react'
import { Check, Copy } from 'lucide-react'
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

// http 等非安全上下文下 navigator.clipboard 不存在，退回 execCommand
async function copyText(text: string) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // 继续走降级路径
    }
  }
  const area = document.createElement('textarea')
  area.value = text
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  const ok = document.execCommand('copy')
  document.body.removeChild(area)
  return ok
}

function CodeBlock({ children }: { children?: ReactNode }) {
  const preRef = useRef<HTMLPreElement>(null)
  const [copied, setCopied] = useState(false)

  async function handleCopy() {
    const text = preRef.current?.textContent ?? ''
    if (!text || copied) return
    if (await copyText(text)) {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    }
  }

  return (
    <div className="codeBlockWrap">
      <pre ref={preRef}>{children}</pre>
      <button
        className={`codeBlockCopyBtn${copied ? ' copied' : ''}`}
        onClick={handleCopy}
        title={copied ? '已复制' : '复制'}
        type="button"
      >
        {copied ? <Check size={14} /> : <Copy size={14} />}
      </button>
    </div>
  )
}

export function MarkdownRenderer({ content, remarkPlugins = [] }: { content: string; remarkPlugins?: Plugin[] }) {
  return (
    <div className="markdown-body">
      <Markdown
        remarkPlugins={[remarkGfm, ...remarkPlugins]}
        rehypePlugins={[rehypeHighlight]}
        components={{ pre: CodeBlock }}
      >
        {normalizeStreamContent(content)}
      </Markdown>
    </div>
  )
}
