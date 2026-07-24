import { NextRequest } from 'next/server'
import { backendApiUrl } from '@/lib/api-config'

export const runtime = 'nodejs'
export const dynamic = 'force-dynamic'

export async function POST(request: NextRequest) {
  const body = await request.text()
  const upstream = await fetch(backendApiUrl('/workflows/generate/stream'), {
    method: 'POST',
    headers: {
      'Content-Type': request.headers.get('content-type') || 'application/json',
      Accept: 'text/event-stream',
      ...(request.headers.get('cookie') ? { Cookie: request.headers.get('cookie')! } : {}),
      ...(request.headers.get('authorization') ? { Authorization: request.headers.get('authorization')! } : {}),
      ...(request.headers.get('x-csrf-token') ? { 'X-CSRF-Token': request.headers.get('x-csrf-token')! } : {}),
      ...(request.headers.get('x-workspace-id') ? { 'X-Workspace-ID': request.headers.get('x-workspace-id')! } : {}),
    },
    body,
    cache: 'no-store',
  })

  if (!upstream.body) {
    return new Response(await upstream.text(), {
      status: upstream.status,
      headers: { 'Content-Type': upstream.headers.get('content-type') || 'text/plain; charset=utf-8' },
    })
  }

  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      'Content-Type': 'text/event-stream; charset=utf-8',
      'Cache-Control': 'no-cache, no-transform',
      Connection: 'keep-alive',
      'X-Accel-Buffering': 'no',
    },
  })
}
