import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: '千智启源智能工作台',
  description: '杭州千智启源智能科技有限公司的企业智能工作台',
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="zh-CN"><body>{children}</body></html>
}
