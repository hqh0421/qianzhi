import { useToastStore } from '@/stores/toast'

type ModelSettingsToastSource = {
  addToast: (type: 'info', message: string) => void
}

export function showModelSettingsInfo(message: string) {
  const { addToast } = useToastStore.getState() as ModelSettingsToastSource
  addToast('info', message)
}
