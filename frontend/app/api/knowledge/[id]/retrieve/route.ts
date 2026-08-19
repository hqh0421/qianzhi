import { NextRequest, NextResponse } from 'next/server'
import { backendApiUrl } from '@/lib/api-config'

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params
    const body = await request.json()

    const res = await fetch(backendApiUrl(`/knowledge-bases/${id}/retrieve`), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Cookie': request.headers.get('cookie') || '',
        'X-CSRF-Token': request.headers.get('x-csrf-token') || '',
        'X-Workspace-ID': request.headers.get('x-workspace-id') || '',
      },
      body: JSON.stringify(body),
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
