#!/usr/bin/env node
/**
 * ELK 布局命令行工具。
 * 从 stdin 读取 { nodes, edges }，输出 { nodeId: {x, y} }。
 * 供 Python 后端调用，保证前后端布局引擎完全一致。
 */

import ELK from 'elkjs'

const DEFAULT_NODE_WIDTH = 200
const DEFAULT_NODE_HEIGHT = 80

const ROOT_LAYOUT_OPTIONS = {
  'elk.algorithm': 'layered',
  'elk.direction': 'RIGHT',
  'elk.layered.spacing.nodeNodeBetweenLayers': '180',
  'elk.spacing.nodeNode': '90',
  'elk.spacing.edgeNode': '60',
  'elk.spacing.edgeEdge': '40',
  'elk.spacing.portPort': '24',
  'elk.portConstraints': 'FIXED_ORDER',
  'elk.layered.considerModelOrder.strategy': 'PREFER_EDGES',
  'elk.layered.nodePlacement.strategy': 'NETWORK_SIMPLEX',
  'elk.layered.nodePlacement.favorStraightEdges': 'true',
  'elk.layered.nodePlacement.linearSegments.deflectionDampening': '0.5',
  'elk.layered.nodePlacement.networkSimplex.nodeFlexibility': 'NODE_SIZE',
  'elk.edgeRouting': 'SPLINES',
  'elk.layered.edgeRouting.selfLoopPlacement': 'NORTH',
  'elk.layered.edgeRouting.sloppySplineRouting': 'false',
  'elk.layered.edgeRouting.splines.mode': 'CONSERVATIVE',
  'elk.layered.crossingMinimization.strategy': 'LAYER_SWEEP',
  'elk.layered.crossingMinimization.greedySwitch.type': 'TWO_SIDED',
  'elk.layered.crossingMinimization.semiInteractive': 'true',
  'elk.layered.crossingMinimization.hierarchicalSweepiness': '0.9',
  'elk.layered.layering.strategy': 'NETWORK_SIMPLEX',
  'elk.layered.layering.networkSimplex.nodeFlexibility': 'NODE_SIZE',
  'elk.layered.layering.minWidth.upperBoundOnWidth': '4',
  'elk.layered.cycleBreaking.strategy': 'DEPTH_FIRST',
  'elk.separateConnectedComponents': 'true',
  'elk.spacing.componentComponent': '120',
  'elk.layered.thoroughness': '10',
  'elk.hierarchyHandling': 'INCLUDE_CHILDREN',
  'elk.contentAlignment': 'V_TOP H_LEFT',
  'elk.alignment': 'AUTOMATIC',
}

function isMultiOutput(node) {
  const type = node.blockType || node.type || ''
  return type === 'condition' || type === 'router'
}

function buildPorts(node, outgoingEdges) {
  if (outgoingEdges.length <= 1) return null

  const sorted = [...outgoingEdges].sort((a, b) => {
    const ha = a.sourceHandle || ''
    const hb = b.sourceHandle || ''
    return ha.localeCompare(hb)
  })

  const ports = sorted.map((edge, index) => ({
    id: `${node.id}-port-${edge.sourceHandle || index}`,
    layoutOptions: {
      'port.side': 'EAST',
      'port.index': String(index),
    },
  }))

  const portMap = new Map()
  sorted.forEach((edge, index) => {
    portMap.set(edge.id, `${node.id}-port-${edge.sourceHandle || index}`)
  })

  return { ports, portMap }
}

async function runElk(input) {
  const elk = new ELK()
  const { nodes = [], edges = [] } = input

  const nodeSet = new Set(nodes.map((n) => n.id))
  const validEdges = edges.filter((e) => nodeSet.has(e.source) && nodeSet.has(e.target))

  const elkNodes = []
  const elkEdges = []
  const edgeToPortMap = new Map()

  for (const node of nodes) {
    const outgoing = validEdges.filter((e) => e.source === node.id)
    const portsResult = isMultiOutput(node) ? buildPorts(node, outgoing) : null

    const width = node.width || DEFAULT_NODE_WIDTH
    const height = node.height || DEFAULT_NODE_HEIGHT

    if (portsResult) {
      elkNodes.push({
        id: node.id,
        width,
        height,
        ports: portsResult.ports,
        layoutOptions: { 'elk.portConstraints': 'FIXED_ORDER' },
      })
      portsResult.portMap.forEach((portId, edgeId) => {
        edgeToPortMap.set(edgeId, portId)
      })
    } else {
      elkNodes.push({ id: node.id, width, height })
    }
  }

  for (const edge of validEdges) {
    const sourcePort = edgeToPortMap.get(edge.id)
    elkEdges.push({
      id: edge.id || `e-${edge.source}-${edge.target}`,
      sources: [edge.source],
      targets: [edge.target],
      sourcePort,
    })
  }

  const graph = {
    id: 'workflow-root',
    layoutOptions: ROOT_LAYOUT_OPTIONS,
    children: elkNodes,
    edges: elkEdges,
  }

  const layoutedGraph = await elk.layout(graph)
  const result = {}

  function visit(node) {
    node.children?.forEach((child) => {
      result[child.id] = { x: child.x ?? 0, y: child.y ?? 0 }
      if (child.children?.length) visit(child)
    })
  }

  visit(layoutedGraph)
  return result
}

async function main() {
  let input = ''
  process.stdin.setEncoding('utf8')
  process.stdin.on('data', (chunk) => {
    input += chunk
  })

  await new Promise((resolve) => {
    process.stdin.on('end', resolve)
  })

  try {
    const data = JSON.parse(input)
    const result = await runElk(data)
    process.stdout.write(JSON.stringify(result))
  } catch (error) {
    process.stderr.write(String(error))
    process.exit(1)
  }
}

main()
