'use client'

import Link from 'next/link'
import Script from 'next/script'
import { ArrowLeft } from 'lucide-react'
import ModelProviderSettings from '@/features/model-settings/components/model-provider-settings'
import './page.css'

export default function ModelSettingsPage() {
  return (
    <main className="modelSettingsPage settingsShell">
      <Script src="/ragflow/iconfont.js" strategy="afterInteractive" />
      <section className="settingsWorkspace">
        <div className="pageTopBar">
          <Link className="backLink" href="/">
            <ArrowLeft size={16} />
            返回工作台
          </Link>
        </div>
        <ModelProviderSettings />
      </section>
    </main>
  )
}
