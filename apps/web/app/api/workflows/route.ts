import { NextResponse } from 'next/server'
import { readWorkflows } from '@/lib/server-workflows'

export const runtime = 'nodejs'

export async function GET() {
  const workflows = await readWorkflows()
  return NextResponse.json({ workflows })
}
