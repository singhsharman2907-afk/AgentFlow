import {
  addEdge,
  applyEdgeChanges,
  applyNodeChanges,
  type Connection,
  type Edge,
  type EdgeChange,
  type NodeChange,
} from '@xyflow/react';
import { Play, Plus, Save, ShieldAlert, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import { WorkflowCanvas } from '../components/workflow/WorkflowCanvas';
import type { Agent, GraphDefinition, Workflow, WorkflowConfig, WorkflowNodeDef } from '../types';

export function WorkflowBuilderPage() {
  const navigate = useNavigate();
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [selectedWfId, setSelectedWfId] = useState<string>('');

  const [name, setName] = useState('Custom Multi-Agent Workflow');
  const [description, setDescription] = useState('');
  const [graph, setGraph] = useState<GraphDefinition>({ nodes: [], edges: [] });
  const [config, setConfig] = useState<WorkflowConfig>({
    require_human_approval: false,
    max_revisions: 2,
    max_retries: 2,
  });

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [runPrompt, setRunPrompt] = useState('');
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const loadData = async () => {
    const [wfs, ags] = await Promise.all([api.workflows.list(), api.agents.list()]);
    setWorkflows(wfs);
    setAgents(ags);
    if (wfs.length > 0 && !selectedWfId) {
      selectWorkflow(wfs[0]);
    }
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, []);

  const selectWorkflow = (wf: Workflow) => {
    setSelectedWfId(wf.id);
    setName(wf.name);
    setDescription(wf.description);
    setGraph(wf.graph_definition);
    setConfig({
      require_human_approval: wf.config?.require_human_approval ?? false,
      max_revisions: wf.config?.max_revisions ?? 2,
      max_retries: wf.config?.max_retries ?? 2,
    });
    setSelectedNodeId(null);
    setStatusMsg('');
    setErrorMsg('');
  };

  const handleNodesChange = (changes: NodeChange[]) => {
    setGraph((prev) => {
      const rfNodes = prev.nodes.map((n) => ({
        id: n.id,
        type: n.type,
        position: n.position,
        data: n.data,
      }));
      const updated = applyNodeChanges(changes, rfNodes);
      return {
        ...prev,
        nodes: updated.map((u) => ({
          id: u.id,
          type: (u.type as WorkflowNodeDef['type']) || 'agent',
          position: u.position,
          data: u.data as WorkflowNodeDef['data'],
        })),
      };
    });
  };

  const handleEdgesChange = (changes: EdgeChange[]) => {
    setGraph((prev) => {
      const currentEdges: Edge[] = prev.edges.map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label ?? undefined,
      }));
      const updated = applyEdgeChanges<Edge>(changes, currentEdges);
      return {
        ...prev,
        edges: updated.map((u) => ({
          id: u.id,
          source: u.source,
          target: u.target,
          label: typeof u.label === 'string' ? u.label : undefined,
          condition: prev.edges.find((e) => e.id === u.id)?.condition,
        })),
      };
    });
  };

  const handleConnect = (connection: Connection) => {
    if (!connection.source || !connection.target) return;
    setGraph((prev) => {
      const currentEdges: Edge[] = prev.edges.map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label ?? undefined,
      }));
      const nextEdges = addEdge<Edge>(
        {
          ...connection,
          id: `e-${connection.source}-${connection.target}-${Date.now().toString(36)}`,
        },
        currentEdges
      );
      return {
        ...prev,
        edges: nextEdges.map((e) => ({
          id: e.id,
          source: e.source,
          target: e.target,
          label: typeof e.label === 'string' ? e.label : undefined,
          condition: prev.edges.find((old) => old.id === e.id)?.condition,
        })),
      };
    });
  };

  const addAgentNode = (agent: Agent) => {
    const id = `${agent.role}_${Date.now().toString(36)}`;
    const x = 120 + graph.nodes.length * 220;
    const newNode: WorkflowNodeDef = {
      id,
      type: 'agent',
      position: { x: Math.min(x, 1200), y: 180 },
      data: {
        label: agent.name,
        role: agent.role,
        agent_id: agent.id,
      },
    };
    setGraph((prev) => ({ ...prev, nodes: [...prev.nodes, newNode] }));
    setSelectedNodeId(id);
  };

  const addApprovalNode = () => {
    const id = `approval_${Date.now().toString(36)}`;
    const newNode: WorkflowNodeDef = {
      id,
      type: 'approval',
      position: { x: 120 + graph.nodes.length * 220, y: 180 },
      data: {
        label: 'Human Approval Gate',
        role: 'approval',
        optional: false,
      },
    };
    setGraph((prev) => ({ ...prev, nodes: [...prev.nodes, newNode] }));
    setSelectedNodeId(id);
  };

  const removeSelectedNode = () => {
    if (!selectedNodeId) return;
    setGraph((prev) => ({
      nodes: prev.nodes.filter((n) => n.id !== selectedNodeId),
      edges: prev.edges.filter((e) => e.source !== selectedNodeId && e.target !== selectedNodeId),
    }));
    setSelectedNodeId(null);
  };

  const handleSave = async (asNew = false) => {
    setSaving(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      if (asNew || !selectedWfId) {
        const created = await api.workflows.create({
          name: asNew ? `${name} (Copy)` : name,
          description,
          graph_definition: graph,
          config,
        });
        setWorkflows((prev) => [created, ...prev]);
        setSelectedWfId(created.id);
        setStatusMsg('Created new workflow.');
      } else {
        const updated = await api.workflows.update(selectedWfId, {
          name,
          description,
          graph_definition: graph,
          config,
        });
        setWorkflows((prev) => prev.map((w) => (w.id === updated.id ? updated : w)));
        setStatusMsg('Workflow saved.');
      }
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : 'Failed to save workflow');
    } finally {
      setSaving(false);
    }
  };

  const handleRun = async () => {
    if (!selectedWfId || runPrompt.trim().length < 5) return;
    setErrorMsg('');
    try {
      const exec = await api.workflows.execute(selectedWfId, {
        input_prompt: runPrompt,
        require_human_approval: config.require_human_approval,
      });
      navigate(`/executions/${exec.id}`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : 'Failed to run workflow');
    }
  };

  const selectedNode = graph.nodes.find((n) => n.id === selectedNodeId);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Workflow Builder
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Design LangGraph multi-agent DAGs, conditional revision edges, and approval checkpoints.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => handleSave(false)}
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium transition-colors"
          >
            <Save className="w-3.5 h-3.5" />
            Save Changes
          </button>
          <button
            onClick={() => handleSave(true)}
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            Save as New
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-500">
          {statusMsg}
        </div>
      )}
      {errorMsg && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-xs text-rose-500">
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Left Palette */}
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4 space-y-3">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Saved Workflows
            </label>
            <select
              value={selectedWfId}
              onChange={(e) => {
                const found = workflows.find((w) => w.id === e.target.value);
                if (found) selectWorkflow(found);
              }}
              className="w-full text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2"
            >
              {workflows.map((wf) => (
                <option key={wf.id} value={wf.id}>
                  {wf.name}
                </option>
              ))}
            </select>

            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Workflow name"
              className="w-full text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2"
            />
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Description"
              className="w-full text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 resize-none"
            />
          </div>

          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4 space-y-2.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Add Nodes to Canvas
            </p>
            <div className="space-y-1.5">
              {agents.map((ag) => (
                <button
                  key={ag.id}
                  onClick={() => addAgentNode(ag)}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-800 text-xs hover:border-indigo-500/50 hover:bg-indigo-500/5 transition-colors text-left"
                >
                  <span className="font-medium truncate">{ag.name}</span>
                  <Plus className="w-3.5 h-3.5 text-indigo-500 shrink-0" />
                </button>
              ))}
              <button
                onClick={addApprovalNode}
                className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-amber-500/30 bg-amber-500/5 text-xs text-amber-600 dark:text-amber-400 hover:bg-amber-500/10 transition-colors"
              >
                <span className="flex items-center gap-1.5 font-medium">
                  <ShieldAlert className="w-3.5 h-3.5" />
                  Approval Checkpoint
                </span>
                <Plus className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4 space-y-3">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Execution Policies
            </p>
            <label className="flex items-center gap-2 text-xs">
              <input
                type="checkbox"
                checked={config.require_human_approval}
                onChange={(e) =>
                  setConfig((c) => ({ ...c, require_human_approval: e.target.checked }))
                }
              />
              Pause at optional approval gates
            </label>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[11px] text-slate-500">Max Revisions</label>
                <input
                  type="number"
                  min={0}
                  max={5}
                  value={config.max_revisions}
                  onChange={(e) =>
                    setConfig((c) => ({ ...c, max_revisions: Number(e.target.value) }))
                  }
                  className="w-full mt-1 text-xs rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2 py-1"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500">Max Retries</label>
                <input
                  type="number"
                  min={0}
                  max={5}
                  value={config.max_retries}
                  onChange={(e) =>
                    setConfig((c) => ({ ...c, max_retries: Number(e.target.value) }))
                  }
                  className="w-full mt-1 text-xs rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2 py-1"
                />
              </div>
            </div>
          </div>
        </div>

        {/* Right React Flow Canvas + Node Inspector + Quick Execute */}
        <div className="lg:col-span-3 space-y-4">
          <WorkflowCanvas
            graph={graph}
            editable
            onNodesChange={handleNodesChange}
            onEdgesChange={handleEdgesChange}
            onConnect={handleConnect}
            onNodeClick={(nid) => setSelectedNodeId(nid)}
            heightClass="h-[460px]"
          />

          {selectedNode && (
            <div className="rounded-xl border border-indigo-500/30 bg-white dark:bg-slate-900/80 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <p className="text-xs font-mono text-indigo-500 uppercase">
                  Selected Node: {selectedNode.id}
                </p>
                <p className="text-sm font-semibold">{String(selectedNode.data.label || selectedNode.id)}</p>
                <p className="text-xs text-slate-500">
                  Drag handles between nodes to connect dependencies, or click Delete to remove.
                </p>
              </div>
              <button
                onClick={removeSelectedNode}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/10 text-rose-500 hover:bg-rose-500/20 text-xs font-medium shrink-0"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Remove Node
              </button>
            </div>
          )}

          {/* Execute Selected Workflow */}
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4 flex flex-col sm:flex-row gap-3">
            <input
              type="text"
              value={runPrompt}
              onChange={(e) => setRunPrompt(e.target.value)}
              placeholder="Enter task prompt to run this workflow..."
              className="flex-1 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3.5 py-2 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
            <button
              onClick={handleRun}
              disabled={!selectedWfId || runPrompt.trim().length < 5}
              className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium disabled:opacity-50"
            >
              <Play className="w-4 h-4 fill-current" />
              Run Workflow
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
