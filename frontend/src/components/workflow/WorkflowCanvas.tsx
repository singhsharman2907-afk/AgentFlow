import {
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  type Connection,
  type Edge,
  type Node,
  type NodeProps,
  type OnEdgesChange,
  type OnNodesChange,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  Bot,
  CheckCircle2,
  FileText,
  FlaskConical,
  Loader2,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { useThemeStore } from '../../store/themeStore';
import type { GraphDefinition } from '../../types';

const ROLE_COLORS: Record<string, string> = {
  planner: 'from-indigo-500 to-violet-500',
  research: 'from-cyan-500 to-blue-500',
  analysis: 'from-emerald-500 to-teal-500',
  writer: 'from-amber-500 to-orange-500',
  reviewer: 'from-rose-500 to-pink-500',
  approval: 'from-yellow-500 to-amber-500',
  custom: 'from-slate-500 to-slate-600',
};

const ROLE_ICONS: Record<string, typeof Bot> = {
  planner: Sparkles,
  research: Search,
  analysis: FlaskConical,
  writer: FileText,
  reviewer: ShieldCheck,
  approval: ShieldAlert,
};

function AgentFlowNode({ data, selected }: NodeProps) {
  const role = String(data.role || 'custom');
  const status = String(data.executionStatus || 'idle');
  const Icon = ROLE_ICONS[role] || Bot;
  const gradient = ROLE_COLORS[role] || ROLE_COLORS.custom;

  let ringClass = 'border-slate-200 dark:border-slate-700/80';
  if (status === 'running') {
    ringClass = 'border-indigo-500 ring-2 ring-indigo-500/30 shadow-lg shadow-indigo-500/10';
  } else if (status === 'completed') {
    ringClass = 'border-emerald-500/70 ring-1 ring-emerald-500/20';
  } else if (status === 'failed') {
    ringClass = 'border-rose-500 ring-2 ring-rose-500/30';
  } else if (status === 'awaiting_approval') {
    ringClass = 'border-amber-500 ring-2 ring-amber-500/30';
  }

  return (
    <div
      className={`min-w-[190px] rounded-xl bg-white dark:bg-slate-900 border ${ringClass} ${
        selected ? 'ring-2 ring-indigo-400' : ''
      } shadow-md transition-all`}
    >
      <Handle type="target" position={Position.Left} className="!w-2.5 !h-2.5 !bg-indigo-500" />
      <div className="p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <div
              className={`w-7 h-7 rounded-lg bg-gradient-to-br ${gradient} flex items-center justify-center text-white shadow-sm`}
            >
              <Icon className="w-3.5 h-3.5" />
            </div>
            <div>
              <p className="text-xs font-semibold text-slate-900 dark:text-white leading-tight">
                {String(data.label || 'Agent')}
              </p>
              <p className="text-[10px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400">
                {role}
              </p>
            </div>
          </div>

          {status === 'running' && <Loader2 className="w-4 h-4 text-indigo-500 animate-spin" />}
          {status === 'completed' && <CheckCircle2 className="w-4 h-4 text-emerald-500" />}
          {status === 'failed' && <XCircle className="w-4 h-4 text-rose-500" />}
          {status === 'awaiting_approval' && <ShieldAlert className="w-4 h-4 text-amber-500 animate-pulse" />}
        </div>

        {Boolean(data.optional) && (
          <span className="mt-2 inline-block text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
            Optional Gate
          </span>
        )}
      </div>
      <Handle type="source" position={Position.Right} className="!w-2.5 !h-2.5 !bg-indigo-500" />
    </div>
  );
}

const nodeTypes = {
  agent: AgentFlowNode,
  approval: AgentFlowNode,
};

interface WorkflowCanvasProps {
  graph: GraphDefinition;
  nodeStatuses?: Record<string, string>;
  editable?: boolean;
  onNodesChange?: OnNodesChange;
  onEdgesChange?: OnEdgesChange;
  onConnect?: (connection: Connection) => void;
  onNodeClick?: (nodeId: string) => void;
  heightClass?: string;
}

export function WorkflowCanvas({
  graph,
  nodeStatuses = {},
  editable = false,
  onNodesChange,
  onEdgesChange,
  onConnect,
  onNodeClick,
  heightClass = 'h-[420px]',
}: WorkflowCanvasProps) {
  const { theme } = useThemeStore();

  const nodes: Node[] = (graph?.nodes || []).map((n) => ({
    id: n.id,
    type: n.type === 'approval' ? 'approval' : 'agent',
    position: n.position || { x: 0, y: 0 },
    data: {
      ...n.data,
      executionStatus: nodeStatuses[n.id] || 'idle',
    },
  }));

  const edges: Edge[] = (graph?.edges || []).map((e) => {
    const isRevision = e.condition === 'needs_revision';
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      label: e.label || undefined,
      animated: isRevision || nodeStatuses[e.source] === 'running',
      style: {
        stroke: isRevision ? '#f59e0b' : '#6366f1',
        strokeWidth: 2,
        strokeDasharray: isRevision ? '5 4' : undefined,
      },
      labelStyle: {
        fill: theme === 'dark' ? '#cbd5e1' : '#334155',
        fontSize: 11,
        fontWeight: 500,
      },
      labelBgStyle: {
        fill: theme === 'dark' ? '#0f172a' : '#ffffff',
        fillOpacity: 0.9,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: isRevision ? '#f59e0b' : '#6366f1',
      },
    };
  });

  return (
    <div
      className={`${heightClass} w-full rounded-xl overflow-hidden border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950`}
    >
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodesChange={editable ? onNodesChange : undefined}
        onEdgesChange={editable ? onEdgesChange : undefined}
        onConnect={editable ? onConnect : undefined}
        onNodeClick={(_e, node) => onNodeClick?.(node.id)}
        nodesDraggable={editable}
        nodesConnectable={editable}
        elementsSelectable={editable}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        colorMode={theme}
      >
        <Background gap={20} size={1} />
        <Controls />
        <MiniMap zoomable pannable />
      </ReactFlow>
    </div>
  );
}
