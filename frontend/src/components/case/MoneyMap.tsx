import { Background, Controls, type Edge, Handle, MarkerType, type Node, type NodeProps, Position, ReactFlow } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useMemo } from 'react'
import { BANK_NAMES, taka, time } from '@/lib/format'
import { MONEY_STATES } from '@/lib/labels'
import type { CaseDetail, MoneyEdge, MoneyNode, MoneyState } from '@/lib/types'

const COLUMN = 360
const ROW = 150

const LOOKS: Record<MoneyState, string> = {
  victim: 'border-navy bg-navy text-white',
  held: 'border-held bg-held text-white',
  free: 'border-free bg-white text-free',
  moved_on: 'border-quiet bg-white text-quiet',
  cashed: 'border-lost bg-lost text-white',
  spent: 'border-spent bg-wash text-spent',
}

type AccountNode = Node<{ node: MoneyNode }, 'account'>

function AccountBox({ data: { node } }: NodeProps<AccountNode>) {
  return (
    <div className={`w-56 rounded-md border-2 px-3 py-2 ${LOOKS[node.state]}`}>
      <Handle type="target" position={Position.Left} className="opacity-0" />
      <p className="text-sm">{node.bank ? BANK_NAMES[node.bank] : 'Outside the banks'}</p>
      <p className="font-bold">{node.account === 'CASH' ? 'Cash' : node.account}</p>
      <p className="text-sm">
        {MONEY_STATES[node.state]}
        {node.stolen_amount > 0 && `: ${taka(node.stolen_amount)}`}
      </p>
      <Handle type="source" position={Position.Right} className="opacity-0" />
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

function layOut({ nodes, edges }: CaseDetail['money_map']): { nodes: AccountNode[]; edges: Edge[] } {
  const columns = columnsOf(nodes, edges)
  const sizes = new Map<number, number>()
  for (const column of columns.values()) sizes.set(column, (sizes.get(column) ?? 0) + 1)
  const used = new Map<number, number>()

  return {
    nodes: nodes.map((node) => {
      const column = columns.get(node.id) ?? 0
      const row = used.get(column) ?? 0
      used.set(column, row + 1)
      const y = (row - ((sizes.get(column) ?? 1) - 1) / 2) * ROW
      return { id: node.id, type: 'account', position: { x: column * COLUMN, y }, data: { node } }
    }),
    edges: edges.map((edge) => ({
      id: edge.ref,
      source: edge.from_node,
      target: edge.to_node,
      label: `${taka(edge.amount)} at ${time(edge.at)}`,
      markerEnd: { type: MarkerType.ArrowClosed },
      style: { strokeWidth: 2 },
    })),
  }
}

export function MoneyMap({ map }: { map: CaseDetail['money_map'] }) {
  const graph = useMemo(() => layOut(map), [map])
  return (
    <div className="h-96 rounded-md border border-line" role="region" aria-label="Map of where the money went">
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
