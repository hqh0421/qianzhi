import { NextRequest, NextResponse } from 'next/server'
import { backendApiUrl } from '@/lib/api-config'

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params
    const url = new URL(_request.url)
    const page = url.searchParams.get('page') || '1'
    const page_size = url.searchParams.get('page_size') || '20'

    const res = await fetch(backendApiUrl(`/knowledge-bases/${id}/queries?page=${page}&page_size=${page_size}`), {
      cache: 'no-store',
    })

    if (!res.ok) {
      return NextResponse.json({ items: [], total: 0 }, { status: res.status })
    }

    const data = await res.json()
    return NextResponse.json(data)
  } catch (error) {
    return NextResponse.json({ items: [], total: 0 }, { status: 500 })
  }
}
