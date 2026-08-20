import { expect, test } from '@playwright/test'
import { filterMineInstallations, releaseOperationStatus } from '../features/integrations/model/integrations'

const plugin = { id: 'gmail', name: 'Gmail', publisher: '千智官方', category: '办公协作', runtimeReady: true }
const enabled = { id: 'enabled', pluginId: 'gmail', enabled: true }
const disabled = { id: 'disabled', pluginId: 'gmail', enabled: false }

test.describe('integrations pure model', () => {
  test('keeps release operation status and stale threshold semantics', () => {
    const base = { updatedAt: '2026-08-20T00:00:00Z' }
    expect(releaseOperationStatus({ ...base, status: 'succeeded' } as never, 0)).toEqual({ label: '已完成', tone: 'success' })
    expect(releaseOperationStatus({ ...base, status: 'failed' } as never, 0)).toEqual({ label: '失败待复核', tone: 'failed' })
    expect(releaseOperationStatus({ ...base, status: 'in_progress' } as never, Date.parse(base.updatedAt) + 300_000)).toEqual({ label: '执行中', tone: 'pending' })
    expect(releaseOperationStatus({ ...base, status: 'in_progress' } as never, Date.parse(base.updatedAt) + 300_001)).toEqual({ label: '执行中断待复核', tone: 'failed' })
  })

  test('keeps mine search, disabled, connected and needs-config filtering', () => {
    const common = { installations: [enabled, disabled] as never[], plugins: [plugin] as never[], providerConfigs: [], connections: [] }
    expect(filterMineInstallations({ ...common, setupStatuses: [], filter: 'all', query: ' 千智 ' })).toEqual([enabled, disabled])
    expect(filterMineInstallations({ ...common, setupStatuses: [], filter: 'disabled', query: '' })).toEqual([disabled])
    expect(filterMineInstallations({ ...common, setupStatuses: [{ pluginId: 'gmail', configured: true, runtimeReady: true, activeConnectionCount: 1 }] as never[], filter: 'connected', query: '' })).toEqual([enabled, disabled])
    expect(filterMineInstallations({ ...common, setupStatuses: [{ pluginId: 'gmail', configured: false, runtimeReady: true, activeConnectionCount: 0 }] as never[], filter: 'needs_config', query: '' })).toEqual([enabled])
  })

  test('drops installations whose catalog item is unavailable', () => {
    expect(filterMineInstallations({ installations: [enabled] as never[], plugins: [], setupStatuses: [], providerConfigs: [], connections: [], filter: 'all', query: '' })).toEqual([])
  })
})
