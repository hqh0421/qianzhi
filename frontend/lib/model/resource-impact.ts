export type ResourceImpact = {
  resourceType: 'file' | 'model'
  resourceId: string
  impactHash: string
  count: number
  items: Array<{ type: string; id: string; name: string; field: string }>
}
