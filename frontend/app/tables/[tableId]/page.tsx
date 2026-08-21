'use client'

import { useParams } from 'next/navigation'
import { TableDetailPageView } from '@/features/tables/components/table-detail-page-view'
import './page.css'

export default function TableDetailPage() {
  const params = useParams<{ tableId: string }>()
  const tableId = decodeURIComponent(params.tableId)
  return <TableDetailPageView tableId={tableId} />
}
