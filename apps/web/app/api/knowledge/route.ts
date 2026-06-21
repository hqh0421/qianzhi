import { NextRequest, NextResponse } from 'next/server'

const API_BASE = process.env.BACKEND_API_URL || 'http://localhost:8500'

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url)
    const page = searchParams.get('page') || '1'
    const pageSize = searchParams.get('page_size') || '20'

    const res = await fetch(
      `${API_BASE}/api/v1/knowledge-bases?page=${page}&page_size=${pageSize}`,
      { cache: 'no-store' }
    )

    if (!res.ok) {
      return NextResponse.json({ error: 'Failed to fetch knowledge bases' }, { status: res.status })
    }

    const data = await res.json()
    return NextResponse.json(data)
  } catch (error) {
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  }
}

export async function POST(request: NextRequest) {
  try {
    const body = await request.json()

    const res = await fetch(`${API_BASE}/api/v1/knowledge-bases`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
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
