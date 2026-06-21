import { NextRequest, NextResponse } from 'next/server'

const API_BASE = process.env.BACKEND_API_URL || 'http://localhost:8500'

export async function DELETE(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string; docId: string }> }
) {
  try {
    const { id, docId } = await params
    const res = await fetch(`${API_BASE}/api/v1/knowledge-bases/${id}/documents/${docId}`, {
      method: 'DELETE',
    })

    if (!res.ok) {
      return NextResponse.json({ error: 'Failed' }, { status: res.status })
    }

    return NextResponse.json({ ok: true })
  } catch (error) {
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  }
}
