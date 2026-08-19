import { NextRequest, NextResponse } from 'next/server'
import { backendApiUrl } from '@/lib/api-config'

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string; docId: string }> }
) {
  try {
    const { id, docId } = await params
    const backendUrl = backendApiUrl(`/knowledge-bases/${id}/documents/${docId}/download`)

    const res = await fetch(backendUrl, {
      cache: 'no-store',
      headers: {
        'Accept': '*/*',
        // Route Handlers do not forward browser cookies automatically. The
        // FastAPI download endpoint uses the access/workspace cookies to
        // authenticate and scope this otherwise binary-only proxy request.
        'Cookie': request.headers.get('cookie') || '',
        'X-Workspace-ID': request.headers.get('x-workspace-id') || '',
      },
    })

    if (!res.ok) {
      const errorText = await res.text().catch(() => '')
      console.error(`[Download] Backend error ${res.status} for doc ${docId}:`, errorText)
      return NextResponse.json(
        { error: `下载失败: ${res.status}`, detail: errorText },
        { status: res.status }
      )
    }

    const contentType = res.headers.get('content-type') || 'application/octet-stream'
    const contentDisposition = res.headers.get('content-disposition') || `attachment; filename="document"`
    const buffer = await res.arrayBuffer()

    return new NextResponse(buffer, {
      headers: {
        'Content-Type': contentType,
        'Content-Disposition': contentDisposition,
        'Cache-Control': 'private, max-age=3600',
      },
    })
  } catch (error) {
    console.error('[Download] Exception:', error)
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  }
}
