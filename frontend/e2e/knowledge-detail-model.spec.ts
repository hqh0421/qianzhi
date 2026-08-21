import { expect, test } from '@playwright/test'
import {
  getContentTypeConfig,
  getInitialKnowledgeDetailTab,
  shouldPollKnowledgeDocuments,
} from '../features/knowledge/model/knowledge-detail'

test.describe('knowledge detail pure model', () => {
  test('keeps initial tab semantics', () => {
    expect(getInitialKnowledgeDetailTab('settings')).toBe('settings')
    expect(getInitialKnowledgeDetailTab('documents')).toBe('documents')
    expect(getInitialKnowledgeDetailTab('hitTesting')).toBe('documents')
    expect(getInitialKnowledgeDetailTab(null)).toBe('documents')
  })

  test('keeps document polling status semantics', () => {
    expect(shouldPollKnowledgeDocuments([{ status: 'pending' }] as never[])).toBe(true)
    expect(shouldPollKnowledgeDocuments([{ status: 'processing' }] as never[])).toBe(true)
    expect(shouldPollKnowledgeDocuments([{ status: 'completed' }, { status: 'error' }] as never[])).toBe(false)
  })

  test('keeps content type presentation and text fallback', () => {
    expect(getContentTypeConfig('table')).toMatchObject({ label: 'Table', color: '#16a34a' })
    expect(getContentTypeConfig('equation')).toMatchObject({ label: 'Equation', color: '#be185d' })
    expect(getContentTypeConfig('unknown')).toEqual(getContentTypeConfig('text'))
    expect(getContentTypeConfig()).toEqual(getContentTypeConfig('text'))
  })
})
