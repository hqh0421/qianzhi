import { expect, test } from '@playwright/test'
import * as featureApi from '../features/integrations/api/integrations'
import * as legacyApi from '../lib/integrations'

test('integrations feature API keeps the legacy transport functions by identity', () => {
  const names = [
    'listIntegrationCatalog', 'listIntegrationInstallations', 'installIntegration', 'updateIntegrationInstallation',
    'getIntegrationInstallationImpact', 'getIntegrationUpgradePreview', 'upgradeIntegration',
    'getIntegrationRollbackPreview', 'rollbackIntegration', 'listIntegrationReleaseOperations', 'uninstallIntegration',
    'listIntegrationActionTraces',
    'listIntegrationProviderConfigs', 'listIntegrationSetupStatus', 'saveIntegrationProviderConfig',
    'listIntegrationConnections', 'listIntegrationActionBindings', 'setIntegrationActionBinding',
    'startGmailAuthorization', 'startGoogleCalendarAuthorization', 'startOutlookAuthorization',
    'startGitHubAuthorization', 'startNotionAuthorization', 'connectWorkspaceIntegration',
    'refreshIntegrationConnection', 'runIntegrationAcceptance', 'disconnectIntegrationConnection',
    'listOutlookActionExecutions', 'reconcileOutlookActionExecution', 'listGmailMessages', 'getGmailMessage',
  ] as const

  for (const name of names) expect(featureApi[name]).toBe(legacyApi[name])
})
