import { NextRequest, NextResponse } from 'next/server'
import { backendApiUrl } from '@/lib/api-config'

export async function POST(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params
    const res = await fetch(backendApiUrl(`/knowledge-bases/${id}/reindex-all`), {
      method: 'POST',
      cache: 'no-store',
    })

    if (!res.ok) {
      const error = await res.json().catch(() => ({ detail: 'Failed' }))
      return NextResponse.json({ error: error.detail || 'Failed' }, { status: res.status })
    }

    const data = await res.json()
    return NextResponse.json(data)
  } catch (error) {
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  }
}
