import { NextRequest } from 'next/server'

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000'

export async function GET(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params
    const res = await fetch(`${BACKEND_URL}/api/v1/knowledge-bases/${id}/queries/statistics`)
    const data = await res.json()
    if (res.ok) {
      return Response.json(data)
    }
    return Response.json(data, { status: res.status })
  } catch (error: any) {
    return Response.json({ error: error.message || 'Failed to fetch statistics' }, { status: 500 })
  }
}
