import { NextRequest, NextResponse } from 'next/server'
import { backendApiUrl } from '@/lib/api-config'

export async function DELETE(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string; docId: string }> }
) {
  try {
    const { id, docId } = await params
    const res = await fetch(backendApiUrl(`/knowledge-bases/${id}/documents/${docId}`), {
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
