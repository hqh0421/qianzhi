'use client'

import Link from 'next/link'
import { ArrowLeft } from 'lucide-react'
import ModelProviderSettings from './components/model-provider-settings'
import './page.css'

export default function ModelSettingsPage() {
  return (
    <main className="modelSettingsPage settingsShell">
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
