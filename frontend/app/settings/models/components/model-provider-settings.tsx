'use client'

import { ModelSettingsView } from '@/features/model-settings/components/model-settings-view'
import { useModelSettingsController } from '@/features/model-settings/hooks/use-model-settings-controller'

export default function ModelProviderSettings() {
  return <ModelSettingsView {...useModelSettingsController()} />
}
