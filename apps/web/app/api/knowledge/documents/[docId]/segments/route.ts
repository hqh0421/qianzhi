import { NextRequest, NextResponse } from 'next/server'

const API_BASE = process.env.BACKEND_API_URL || 'http://localhost:8500'

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ docId: string }> }
) {
  try {
    const { docId } = await params
    const res = await fetch(
      `${API_BASE}/api/v1/knowledge-bases/documents/${docId}/segments`,
      { cache: 'no-store' }
    )

    if (!res.ok) {
      return NextResponse.json({ items: [], total: 0 })
    }

    const data = await res.json()
    return NextResponse.json(data)
  } catch (error) {
    return NextResponse.json({ items: [], total: 0 })
  }
}
