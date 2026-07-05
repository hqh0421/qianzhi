import type { ElkNode, LayoutOptions } from 'elkjs/lib/elk-api'
import ELK from 'elkjs/lib/elk.bundled.js'
import type { Edge, Node } from 'reactflow'

// ── 常量（对齐 Dify web/app/components/workflow/constants.ts）──
const DEFAULT_NODE_WIDTH = 200
const DEFAULT_NODE_HEIGHT = 80

const NODE_LAYOUT_HORIZONTAL_PADDING = 60
const NODE_LAYOUT_VERTICAL_PADDING = 60

// ── Dify 同款 ELK 配置 ──
const ROOT_LAYOUT_OPTIONS: LayoutOptions = {
  'elk.algorithm': 'layered',
  'elk.direction': 'RIGHT',

  // Spacing
  'elk.layered.spacing.nodeNodeBetweenLayers': '180',
  'elk.spacing.nodeNode': '90',
  'elk.spacing.edgeNode': '60',
  'elk.spacing.edgeEdge': '40',
  'elk.spacing.portPort': '24',

  // Port / 分支顺序
  'elk.portConstraints': 'FIXED_ORDER',
  'elk.layered.considerModelOrder.strategy': 'PREFER_EDGES',

  // Node placement
  'elk.layered.nodePlacement.strategy': 'NETWORK_SIMPLEX',
  'elk.layered.nodePlacement.favorStraightEdges': 'true',
  'elk.layered.nodePlacement.linearSegments.deflectionDampening': '0.5',
  'elk.layered.nodePlacement.networkSimplex.nodeFlexibility': 'NODE_SIZE',

  // Edge routing：样条走线
  'elk.edgeRouting': 'SPLINES',
  'elk.layered.edgeRouting.selfLoopPlacement': 'NORTH',
  'elk.layered.edgeRouting.sloppySplineRouting': 'false',
  'elk.layered.edgeRouting.splines.mode': 'CONSERVATIVE',

  // Crossing minimization
  'elk.layered.crossingMinimization.strategy': 'LAYER_SWEEP',
  'elk.layered.crossingMinimization.greedySwitch.type': 'TWO_SIDED',
  'elk.layered.crossingMinimization.semiInteractive': 'true',
  'elk.layered.crossingMinimization.hierarchicalSweepiness': '0.9',

  // Layering
  'elk.layered.layering.strategy': 'NETWORK_SIMPLEX',
  'elk.layered.layering.networkSimplex.nodeFlexibility': 'NODE_SIZE',
  'elk.layered.layering.minWidth.upperBoundOnWidth': '4',

  // Cycle breaking
  'elk.layered.cycleBreaking.strategy': 'DEPTH_FIRST',

  // Connected components
  'elk.separateConnectedComponents': 'true',
  'elk.spacing.componentComponent': '120',

  // High quality
  'elk.layered.thoroughness': '10',
  'elk.hierarchyHandling': 'INCLUDE_CHILDREN',

  // Content alignment
  'elk.contentAlignment': 'V_TOP H_LEFT',
  'elk.alignment': 'AUTOMATIC',
}

interface ElkPortShape {
  id: string
  layoutOptions?: LayoutOptions
}

interface ElkNodeShape {
  id: string
  width: number
  height: number
  ports?: ElkPortShape[]
  layoutOptions?: LayoutOptions
}

interface ElkEdgeShape {
  id: string
  sources: string[]
  targets: string[]
  sourcePort?: string
  targetPort?: string
}

interface LayoutInfo {
  x: number
  y: number
  width: number
  height: number
  layer?: number
}

interface LayoutBounds {
  minX: number
  minY: number
  maxX: number
  maxY: number
}

export interface LayoutResult {
  nodes: Map<string, LayoutInfo>
  bounds: LayoutBounds
}

let edgeCounter = 0
const nextEdgeId = () => `elk-edge-${edgeCounter++}`

function createElkEdge(source: string, target: string, sourcePort?: string, targetPort?: string): ElkEdgeShape {
  return {
    id: nextEdgeId(),
    sources: [source],
    targets: [target],
    sourcePort,
    targetPort,
  }
}

function getNodeWidth(node: Node): number {
  return (node.width as number) || (node.data?.width as number) || DEFAULT_NODE_WIDTH
}

function getNodeHeight(node: Node): number {
  return (node.height as number) || (node.data?.height as number) || DEFAULT_NODE_HEIGHT
}

function toElkNode(node: Node): ElkNodeShape {
  return {
    id: node.id,
    width: getNodeWidth(node),
    height: getNodeHeight(node),
  }
}

function collectLayout(graph: ElkNode, predicate: (id: string) => boolean): LayoutResult {
  const result = new Map<string, LayoutInfo>()
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity

  const visit = (node: ElkNode) => {
    node.children?.forEach((child: ElkNode) => {
      if (predicate(child.id)) {
        const x = child.x ?? 0
        const y = child.y ?? 0
        const width = child.width ?? DEFAULT_NODE_WIDTH
        const height = child.height ?? DEFAULT_NODE_HEIGHT
        const layer = child?.layoutOptions?.['org.eclipse.elk.layered.layerIndex']

        result.set(child.id, { x, y, width, height, layer: layer ? Number.parseInt(layer) : undefined })
        minX = Math.min(minX, x)
        minY = Math.min(minY, y)
        maxX = Math.max(maxX, x + width)
        maxY = Math.max(maxY, y + height)
      }

      if (child.children?.length) visit(child)
    })
  }

  visit(graph)

  if (!Number.isFinite(minX) || !Number.isFinite(minY)) {
    minX = 0
    minY = 0
    maxX = 0
    maxY = 0
  }

  return {
    nodes: result,
    bounds: { minX, minY, maxX, maxY },
  }
}

function normaliseBounds(layout: LayoutResult): LayoutResult {
  if (layout.nodes.size === 0) return layout

  const offsetX = layout.bounds.minX
  const offsetY = layout.bounds.minY
  const adjustedNodes = new Map<string, LayoutInfo>()

  layout.nodes.forEach((info, id) => {
    adjustedNodes.set(id, { ...info, x: info.x - offsetX, y: info.y - offsetY })
  })

  return {
    nodes: adjustedNodes,
    bounds: {
      minX: 0,
      minY: 0,
      maxX: layout.bounds.maxX - offsetX,
      maxY: layout.bounds.maxY - offsetY,
    },
  }
}

/**
 * 对多输出节点（condition / router）生成固定顺序的 ELK port，
 * 保证分支按 sourceHandle 顺序从上往下排列。
 */
function buildPortsForNode(node: Node, outgoingEdges: Edge[]): { ports: ElkPortShape[]; portMap: Map<string, string> } | null {
  const childEdges = outgoingEdges.filter((edge) => edge.source === node.id)
  if (childEdges.length <= 1) return null

  const sorted = [...childEdges].sort((a, b) => {
    const ha = a.sourceHandle || ''
    const hb = b.sourceHandle || ''
    return ha.localeCompare(hb)
  })

  const ports: ElkPortShape[] = sorted.map((edge, index) => ({
    id: `${node.id}-port-${edge.sourceHandle || index}`,
    layoutOptions: {
      'port.side': 'EAST',
      'port.index': String(index),
    },
  }))

  const portMap = new Map<string, string>()
  sorted.forEach((edge, index) => {
    portMap.set(edge.id, `${node.id}-port-${edge.sourceHandle || index}`)
  })

  return { ports, portMap }
}

function isMultiOutputNode(node: Node): boolean {
  const blockType = (node.data?.blockType as string) || node.type || ''
  return blockType === 'condition' || blockType === 'router'
}

/**
 * Dify 式 ELK 自动布局。
 * 返回每个节点的位置、尺寸以及布局边界。
 */
export async function getLayoutByElk(originNodes: Node[], originEdges: Edge[]): Promise<LayoutResult> {
  edgeCounter = 0
  const elk = new ELK()

  const nodeSet = new Set(originNodes.map((n) => n.id))
  const nodes = originNodes.filter((node) => nodeSet.has(node.id))
  const edges = originEdges.filter((edge) => nodeSet.has(edge.source) && nodeSet.has(edge.target))

  const elkNodes: ElkNodeShape[] = []
  const elkEdges: ElkEdgeShape[] = []
  const edgeToPortMap = new Map<string, string>()

  nodes.forEach((node) => {
    const outgoing = edges.filter((e) => e.source === node.id)
    const portsResult = isMultiOutputNode(node) ? buildPortsForNode(node, outgoing) : null

    if (portsResult) {
      elkNodes.push({
        id: node.id,
        width: getNodeWidth(node),
        height: getNodeHeight(node),
        ports: portsResult.ports,
        layoutOptions: { 'elk.portConstraints': 'FIXED_ORDER' },
      })
      portsResult.portMap.forEach((portId, edgeId) => {
        edgeToPortMap.set(edgeId, portId)
      })
    } else {
      elkNodes.push(toElkNode(node))
    }
  })

  edges.forEach((edge) => {
    const sourcePort = edgeToPortMap.get(edge.id)
    elkEdges.push(createElkEdge(edge.source, edge.target, sourcePort))
  })

  const graph: ElkNode = {
    id: 'workflow-root',
    layoutOptions: ROOT_LAYOUT_OPTIONS,
    children: elkNodes,
    edges: elkEdges,
  }

  const layoutedGraph = await elk.layout(graph)
  const layout = collectLayout(layoutedGraph, () => true)
  return normaliseBounds(layout)
}

/**
 * 把 ELK 返回的布局结果转成 React Flow 的 Node 数组。
 * 同时按层做垂直居中对齐（Dify 同款处理）。
 */
export function applyElkLayout(originNodes: Node[], layout: LayoutResult): Node[] {
  const layerMap = new Map<number, { minY: number; maxHeight: number }>()

  layout.nodes.forEach((info) => {
    if (info.layer === undefined) return
    const existing = layerMap.get(info.layer)
    const newLayerInfo = {
      minY: existing ? Math.min(existing.minY, info.y) : info.y,
      maxHeight: existing ? Math.max(existing.maxHeight, info.height) : info.height,
    }
    layerMap.set(info.layer, newLayerInfo)
  })

  return originNodes.map((node) => {
    const info = layout.nodes.get(node.id)
    if (!info) return node

    let yPosition = info.y
    if (info.layer !== undefined) {
      const layerInfo = layerMap.get(info.layer)
      if (layerInfo) {
        const layerCenterY = layerInfo.minY + layerInfo.maxHeight / 2
        yPosition = layerCenterY - info.height / 2
      }
    }

    return {
      ...node,
      position: {
        x: info.x + NODE_LAYOUT_HORIZONTAL_PADDING,
        y: yPosition + NODE_LAYOUT_VERTICAL_PADDING,
      },
    }
  })
}
