'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  Position,
  Handle,
  NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useWebSocket, WsMessage } from '@/hooks/use-websocket';

// ── Node state from WS ─────────────────────────────────────────────────

type NodeStatus = 'idle' | 'running' | 'completed' | 'blocked' | 'error';

interface AgentNodeData {
  label: string;
  group: string;
  status: NodeStatus;
  lastOutput: string | null;
  [key: string]: unknown;
}

const statusColors: Record<NodeStatus, string> = {
  idle: '#374151',      // gray-700
  running: '#2563eb',   // blue-600
  completed: '#16a34a', // green-600
  blocked: '#dc2626',   // red-600
  error: '#ea580c',     // orange-600
};

const statusBorder: Record<NodeStatus, string> = {
  idle: '2px solid #4b5563',
  running: '2px solid #3b82f6',
  completed: '2px solid #22c55e',
  blocked: '2px solid #ef4444',
  error: '2px solid #f97316',
};

// ── Custom node component ───────────────────────────────────────────────

function AgentNode({ data, selected }: NodeProps<Node<AgentNodeData>>) {
  const nodeData = data as AgentNodeData;
  return (
    <div
      style={{
        border: statusBorder[nodeData.status],
        borderRadius: 8,
        padding: '8px 14px',
        background: '#1a1a2e',
        minWidth: 120,
        cursor: 'pointer',
        boxShadow: selected ? '0 0 0 2px #818cf8' : 'none',
      }}
    >
      <Handle type="target" position={Position.Left} style={{ background: '#6b7280' }} />
      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
        <div
          style={{
            width: 8,
            height: 8,
            borderRadius: '50%',
            background: statusColors[nodeData.status],
            boxShadow: nodeData.status === 'running' ? '0 0 6px 2px #3b82f6' : 'none',
          }}
        />
        <span style={{ fontSize: 12, fontWeight: 600, color: '#e5e7eb' }}>{nodeData.label}</span>
      </div>
      <div style={{ fontSize: 9, color: '#9ca3af', marginTop: 2, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
        {nodeData.group}
      </div>
      <Handle type="source" position={Position.Right} style={{ background: '#6b7280' }} />
    </div>
  );
}

const nodeTypes = { agent: AgentNode };

// ── Graph layout ────────────────────────────────────────────────────────

const GRAPH_NODES: Array<{ id: string; label: string; group: string; col: number; row: number }> = [
  // Analysts (col 0)
  { id: 'market', label: 'Market Analyst', group: 'Analysts', col: 0, row: 0 },
  { id: 'fundamental', label: 'Fundamental', group: 'Analysts', col: 0, row: 1 },
  { id: 'news', label: 'News Analyst', group: 'Analysts', col: 0, row: 2 },
  { id: 'sentiment', label: 'Sentiment', group: 'Analysts', col: 0, row: 3 },
  // Debate (col 1)
  { id: 'bull', label: 'Bull Researcher', group: 'Debate', col: 1, row: 1 },
  { id: 'bear', label: 'Bear Researcher', group: 'Debate', col: 1, row: 2 },
  // Synthesis (col 2)
  { id: 'trader', label: 'Trader', group: 'Synthesis', col: 2, row: 1.5 },
  // Risk (col 3)
  { id: 'lewis', label: 'Lewis (Risk)', group: 'Risk', col: 3, row: 0.5 },
  { id: 'damian', label: 'Damian (Risk)', group: 'Risk', col: 3, row: 1.5 },
  { id: 'joe', label: 'Joe (Risk)', group: 'Risk', col: 3, row: 2.5 },
  // Portfolio Manager (col 4)
  { id: 'pm', label: 'Portfolio Mgr', group: 'Veto', col: 4, row: 1.5 },
];

const GRAPH_EDGES: Array<{ source: string; target: string }> = [
  // Analysts → Debate
  { source: 'market', target: 'bull' },
  { source: 'market', target: 'bear' },
  { source: 'fundamental', target: 'bull' },
  { source: 'fundamental', target: 'bear' },
  { source: 'news', target: 'bull' },
  { source: 'news', target: 'bear' },
  { source: 'sentiment', target: 'bull' },
  { source: 'sentiment', target: 'bear' },
  // Debate → Trader
  { source: 'bull', target: 'trader' },
  { source: 'bear', target: 'trader' },
  // Trader → Risk
  { source: 'trader', target: 'lewis' },
  { source: 'trader', target: 'damian' },
  { source: 'trader', target: 'joe' },
  // Risk → PM
  { source: 'lewis', target: 'pm' },
  { source: 'damian', target: 'pm' },
  { source: 'joe', target: 'pm' },
];

const COL_WIDTH = 200;
const ROW_HEIGHT = 80;
const X_OFFSET = 40;
const Y_OFFSET = 30;

function buildInitialNodes(): Node<AgentNodeData>[] {
  return GRAPH_NODES.map((n) => ({
    id: n.id,
    type: 'agent',
    position: { x: X_OFFSET + n.col * COL_WIDTH, y: Y_OFFSET + n.row * ROW_HEIGHT },
    data: { label: n.label, group: n.group, status: 'idle' as NodeStatus, lastOutput: null },
  }));
}

function buildEdges(): Edge[] {
  return GRAPH_EDGES.map((e, i) => ({
    id: `e-${i}`,
    source: e.source,
    target: e.target,
    animated: false,
    style: { stroke: '#4b5563', strokeWidth: 1.5 },
  }));
}

// ── Main component ──────────────────────────────────────────────────────

interface AgentGraphProps {
  onNodeClick?: (nodeId: string, lastOutput: string | null) => void;
}

export function AgentGraph({ onNodeClick }: AgentGraphProps) {
  const [nodes, setNodes] = useState<Node<AgentNodeData>[]>(buildInitialNodes);
  const edges = useMemo(buildEdges, []);
  const [selectedOutput, setSelectedOutput] = useState<string | null>(null);

  // Subscribe to /ws/agents for real-time node state updates
  const { status: wsStatus, lastMessage } = useWebSocket('/ws/agents', {
    onMessage: useCallback((msg: WsMessage) => {
      if (msg.type === 'node_status' && typeof msg.node_id === 'string') {
        setNodes((prev) =>
          prev.map((n) =>
            n.id === msg.node_id
              ? {
                  ...n,
                  data: {
                    ...n.data,
                    status: (msg.status as NodeStatus) || n.data.status,
                    lastOutput: (msg.output as string) ?? n.data.lastOutput,
                  },
                }
              : n,
          ),
        );
      }
    }, []),
  });

  const handleNodeClick = useCallback(
    (_: React.MouseEvent, node: Node<AgentNodeData>) => {
      setSelectedOutput(node.data.lastOutput);
      onNodeClick?.(node.id, node.data.lastOutput);
    },
    [onNodeClick],
  );

  return (
    <div className="rounded-md border border-border bg-bg-elevated overflow-hidden" style={{ height: 380 }}>
      <div className="flex items-center justify-between px-4 py-2 border-b border-border">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg">
          Agent Graph
        </h2>
        <span className={`text-micro font-mono ${wsStatus === 'connected' ? 'text-positive' : 'text-fg-muted'}`}>
          WS: {wsStatus}
        </span>
      </div>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodeClick={handleNodeClick}
        fitView
        proOptions={{ hideAttribution: true }}
        style={{ background: '#0f0f1a' }}
      >
        <Background color="#1e293b" gap={20} size={1} />
        <Controls
          showInteractive={false}
          style={{ background: '#1a1a2e', border: '1px solid #374151', borderRadius: 6 }}
        />
        <MiniMap
          nodeStrokeColor="#4b5563"
          nodeColor={(n) => statusColors[(n.data as AgentNodeData)?.status ?? 'idle']}
          maskColor="rgba(0,0,0,0.7)"
          style={{ background: '#0f0f1a', border: '1px solid #374151', borderRadius: 6 }}
        />
      </ReactFlow>
      {selectedOutput && (
        <div className="border-t border-border px-4 py-2 bg-bg-surface/50 max-h-24 overflow-auto">
          <div className="text-micro uppercase tracking-wider text-fg-subtle mb-1">Last output</div>
          <pre className="text-xs font-mono text-fg whitespace-pre-wrap">{selectedOutput}</pre>
        </div>
      )}
    </div>
  );
}
