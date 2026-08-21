'use client'

import { useParams, useSearchParams } from 'next/navigation'
import { KnowledgeDetailPageView } from '@/features/knowledge/components/knowledge-detail-page-view'
import { getInitialKnowledgeDetailTab } from '@/features/knowledge/model/knowledge-detail'
import './page.css'

export default function KnowledgeDetailPage() {
  const params = useParams()
  const searchParams = useSearchParams()
  const kbId = params.id as string

  return <KnowledgeDetailPageView kbId={kbId} initialTab={getInitialKnowledgeDetailTab(searchParams.get('tab'))} />
}