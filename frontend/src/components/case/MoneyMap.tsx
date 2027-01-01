import { Background, Controls, type Edge, Handle, MarkerType, type Node, type NodeProps, Position, ReactFlow } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useMemo } from 'react'
import { BANK_NAMES, taka, time } from '@/lib/format'
import { MONEY_STATES } from '@/lib/labels'
import type { CaseDetail, MoneyEdge, MoneyNode, MoneyState } from '@/lib/types'

const COLUMN = 360
const ROW = 105

const LOOKS: Record<MoneyState, string> = {
  victim: 'border-navy bg-navy text-white',
  held: 'border-held bg-held text-white',
  free: 'border-free bg-white text-free',
  moved_on: 'border-quiet bg-white text-quiet',
  cashed: 'border-lost bg-lost text-white',
  spent: 'border-spent bg-wash text-spent',
}

type AccountNode = Node<{ node: MoneyNode; down: boolean }, 'account'>

function AccountBox({ data: { node, down } }: NodeProps<AccountNode>) {
  return (
    <div className={`w-56 rounded-md border-2 px-3 py-2 ${LOOKS[node.state]}`}>
      <Handle type="target" position={down ? Position.Top : Position.Left} className="opacity-0" />
      <p className="text-sm">{node.bank ? BANK_NAMES[node.bank] : 'Outside the banks'}</p>
      <p className="font-bold">{node.account === 'CASH' ? 'Cash' : node.account}</p>
      <p className="text-sm">
        {MONEY_STATES[node.state]}
        {node.stolen_amount > 0 && `: ${taka(node.stolen_amount)}`}
      </p>
      <Handle type="source" position={down ? Position.Bottom : Position.Right} className="opacity-0" />
    </div>
  )
}
const nodeTypes = { account: AccountBox }

/** How many transfers away from the victim each account is. The step limit stops money that goes in a circle. */
function columnsOf(nodes: MoneyNode[], edges: MoneyEdge[]): Map<string, number> {
  const columns = new Map(nodes.map((node) => [node.id, 0]))
  for (let round = 1; round < nodes.length; round++) {
    for (const edge of edges) {
      const next = (columns.get(edge.from_node) ?? 0) + 1
      if (next > (columns.get(edge.to_node) ?? 0) && next < nodes.length) columns.set(edge.to_node, next)
    }
  }
  return columns
}

/** From left to right, or from top to bottom on a narrow screen, unless too many accounts stand side by side. */
function layOut({ nodes, edges }: CaseDetail['money_map'], narrow: boolean): { nodes: AccountNode[]; edges: Edge[]; rows: number } {
  const columns = columnsOf(nodes, edges)
  const sizes = new Map<number, number>()
  for (const column of columns.values()) sizes.set(column, (sizes.get(column) ?? 0) + 1)
  const rows = Math.max(...sizes.values())
  const down = narrow && rows <= 2
  const used = new Map<number, number>()

  return {
    rows: down ? sizes.size * 1.6 : rows,
    nodes: nodes.map((node) => {
      const column = columns.get(node.id) ?? 0
      const row = used.get(column) ?? 0
      used.set(column, row + 1)
      const side = row - ((sizes.get(column) ?? 1) - 1) / 2
      const position = down ? { x: side * 240, y: column * 160 } : { x: column * COLUMN, y: side * ROW }
      return { id: node.id, type: 'account', position, data: { node, down } }
    }),
    edges: edges.map((edge) => ({
      id: edge.ref,
      source: edge.from_node,
      target: edge.to_node,
      label: `${taka(edge.amount)}${edge.stolen_amount < edge.amount ? `, ${taka(edge.stolen_amount)} of it stolen,` : ''} at ${time(edge.at)}`,
      markerEnd: { type: MarkerType.ArrowClosed },
      style: { strokeWidth: 2 },
    })),
  }
}

export function MoneyMap({ map }: { map: CaseDetail['money_map'] }) {
  const graph = useMemo(() => layOut(map, window.innerWidth < 640), [map])
  return (
    // Money split over many accounts needs a taller map.
    <div
      style={{ height: Math.min(1000, Math.max(384, graph.rows * 85)) }}
      className="rounded-md border border-line"
      role="region"
      aria-label="Map of where the money went"
    >
      <ReactFlow
        // A new account needs a new fit, and this is the simplest way to ask for it.
        key={map.nodes.length}
        nodes={graph.nodes}
        edges={graph.edges}
        nodeTypes={nodeTypes}
        className="light"
        fitView
        fitViewOptions={{ maxZoom: 1, padding: '32px' }}
        minZoom={0.2}
        nodesDraggable={false}
        nodesConnectable={false}
        zoomOnScroll={false}
        preventScrolling={false}
      >
        <Background color="var(--color-line)" />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  )
}
