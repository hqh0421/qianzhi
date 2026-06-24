import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: '千智 MVP',
  description: '小场景、高可控、开箱即用的智能体平台'
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  )
}
