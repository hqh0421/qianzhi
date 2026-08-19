import { NextRequest, NextResponse } from 'next/server'
import { backendApiUrl } from '@/lib/api-config'

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params
    const res = await fetch(backendApiUrl(`/knowledge-bases/${id}/documents`), {
      cache: 'no-store',
    })

    if (!res.ok) {
      return NextResponse.json({ items: [], total: 0 })
    }

    const data = await res.json()
    return NextResponse.json(data)
  } catch (error) {
    return NextResponse.json({ items: [], total: 0 })
  }
}

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params
    const formData = await request.formData()

    const res = await fetch(backendApiUrl(`/knowledge-bases/${id}/documents/upload`), {
      method: 'POST',
      body: formData,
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
