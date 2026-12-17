import { Bot, Edit3, Plus, Trash2, Wrench, X } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { api, ApiError } from '../api/client';
import { StatusBadge } from '../components/common/StatusBadge';
import type { Agent, AgentRole } from '../types';

const ALL_TOOLS = ['web_search', 'web_fetch', 'calculator', 'memory_search', 'memory_store'];

export function AgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Agent | null>(null);
  const [error, setError] = useState('');

  const [name, setName] = useState('');
  const [role, setRole] = useState<AgentRole>('custom');
  const [description, setDescription] = useState('');
  const [instructions, setInstructions] = useState('');
  const [tools, setTools] = useState<string[]>(['memory_search']);

  const load = () => api.agents.list().then(setAgents).catch(() => {});

  useEffect(() => {
    load();
  }, []);

  const openCreate = () => {
    setEditing(null);
    setName('');
    setRole('custom');
    setDescription('');
    setInstructions('');
    setTools(['memory_search']);
    setError('');
    setModalOpen(true);
  };

  const openEdit = (agent: Agent) => {
    setEditing(agent);
    setName(agent.name);
    setRole(agent.role);
    setDescription(agent.description);
    setInstructions(agent.system_instructions);
    setTools(agent.available_tools);
    setError('');
    setModalOpen(true);
  };

  const toggleTool = (tool: string) => {
    setTools((prev) => (prev.includes(tool) ? prev.filter((t) => t !== tool) : [...prev, tool]));
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      if (editing) {
        await api.agents.update(editing.id, {
          name,
          role,
          description,
          system_instructions: instructions,
          available_tools: tools,
        });
      } else {
        await api.agents.create({
          name,
          role,
          description,
          system_instructions: instructions,
          available_tools: tools,
        });
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to save agent');
    }
  };

  const handleDelete = async (agent: Agent) => {
    if (!confirm(`Delete agent "${agent.name}"?`)) return;
    await api.agents.remove(agent.id);
    await load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Specialized Agents
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Configure roles, system prompts, JSON schemas, and sandboxed tool permissions.
          </p>
        </div>
        <button
          onClick={openCreate}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium"
        >
          <Plus className="w-4 h-4" />
          New Custom Agent
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        {agents.map((agent) => (
          <div
            key={agent.id}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 flex flex-col justify-between gap-4"
          >
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-lg bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-500">
                    <Bot className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                      {agent.name}
                    </h3>
                    <p className="text-[11px] font-mono uppercase text-indigo-500">
                      {agent.role} {agent.is_default ? '· core' : '· custom'}
                    </p>
                  </div>
                </div>
                <StatusBadge status={agent.status} />
              </div>

              <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                {agent.description || 'Custom workflow agent'}
              </p>

              <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200/70 dark:border-slate-800 text-[11px] font-mono text-slate-600 dark:text-slate-400 line-clamp-3">
                {agent.system_instructions}
              </div>

              <div className="flex flex-wrap gap-1.5">
                {agent.available_tools.length === 0 ? (
                  <span className="text-[11px] text-slate-400">No external tools</span>
                ) : (
                  agent.available_tools.map((tool) => (
                    <span
                      key={tool}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-[11px] font-mono text-slate-700 dark:text-slate-300"
                    >
                      <Wrench className="w-2.5 h-2.5 text-indigo-500" />
                      {tool}
                    </span>
                  ))
                )}
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-100 dark:border-slate-800">
              <button
                onClick={() => openEdit(agent)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <Edit3 className="w-3.5 h-3.5" />
                Configure
              </button>
              {!agent.is_default && (
                <button
                  onClick={() => handleDelete(agent)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-rose-500 hover:bg-rose-500/10"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Delete
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">
                {editing ? `Edit ${editing.name}` : 'Create Custom Agent'}
              </h2>
              <button
                onClick={() => setModalOpen(false)}
                className="p-1 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {error && (
              <div className="p-2.5 rounded-lg bg-rose-500/10 text-xs text-rose-500">{error}</div>
            )}

            <form onSubmit={handleSave} className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium mb-1">Agent Name</label>
                  <input
                    required
                    minLength={2}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">Role</label>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value as AgentRole)}
                    className="w-full text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2"
                  >
                    <option value="planner">planner</option>
                    <option value="research">research</option>
                    <option value="analysis">analysis</option>
                    <option value="writer">writer</option>
                    <option value="reviewer">reviewer</option>
                    <option value="custom">custom</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium mb-1">Description</label>
                <input
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2"
                />
              </div>

              <div>
                <label className="block text-xs font-medium mb-1">System Instructions</label>
                <textarea
                  required
                  minLength={10}
                  rows={4}
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  className="w-full text-xs font-mono rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 p-3"
                />
              </div>

              <div>
                <label className="block text-xs font-medium mb-1.5">Allowed Tools</label>
                <div className="flex flex-wrap gap-2">
                  {ALL_TOOLS.map((t) => {
                    const active = tools.includes(t);
                    return (
                      <button
                        type="button"
                        key={t}
                        onClick={() => toggleTool(t)}
                        className={`px-2.5 py-1 rounded-md text-xs font-mono border transition-colors ${
                          active
                            ? 'bg-indigo-600 text-white border-indigo-600'
                            : 'bg-slate-50 dark:bg-slate-950 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-400'
                        }`}
                      >
                        {t}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 rounded-lg text-xs font-medium border border-slate-200 dark:border-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-lg text-xs font-medium bg-indigo-600 hover:bg-indigo-500 text-white"
                >
                  Save Agent
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
