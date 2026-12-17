import {
  Activity,
  ArrowUpRight,
  Bot,
  CheckCircle2,
  Coins,
  Play,
  ShieldCheck,
  Sparkles,
  Zap,
} from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import { MetricCard } from '../components/common/MetricCard';
import { StatusBadge } from '../components/common/StatusBadge';
import type { Agent, UsageSummary, Workflow, WorkflowExecution } from '../types';

const EXAMPLE_PROMPTS = [
  'Research the top 5 AI startups, compare their products, analyze their business models and generate a professional report.',
  'Evaluate leading open-source LLM orchestration frameworks (LangGraph, CrewAI, AutoGen) for enterprise production deployment.',
  'Analyze the unit economics and GTM strategies of modern AI developer infrastructure platforms.',
];

export function OverviewPage() {
  const navigate = useNavigate();
  const [prompt, setPrompt] = useState(EXAMPLE_PROMPTS[0]);
  const [selectedWorkflowId, setSelectedWorkflowId] = useState<string>('');
  const [requireApproval, setRequireApproval] = useState(false);
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState('');

  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);
  const [usage, setUsage] = useState<UsageSummary | null>(null);

  useEffect(() => {
    Promise.all([
      api.workflows.list(),
      api.agents.list(),
      api.executions.list(8),
      api.usage.summary(),
    ])
      .then(([wfs, ags, exs, usg]) => {
        setWorkflows(wfs);
        if (wfs.length > 0) setSelectedWorkflowId(wfs[0].id);
        setAgents(ags);
        setExecutions(exs);
        setUsage(usg);
      })
      .catch(() => {});
  }, []);

  const handleLaunch = async (e: FormEvent) => {
    e.preventDefault();
    if (!prompt.trim()) return;
    setError('');
    setLaunching(true);
    try {
      const exec = await api.executions.quickRun({
        input_prompt: prompt,
        workflow_id: selectedWorkflowId || undefined,
        require_human_approval: requireApproval,
      });
      navigate(`/executions/${exec.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to launch multi-agent workflow');
    } finally {
      setLaunching(false);
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Command Center
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Launch autonomous multi-agent workflows and monitor live collaboration.
          </p>
        </div>
        <Link
          to="/workflows"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-slate-900 text-white dark:bg-white dark:text-slate-900 hover:opacity-90 transition-opacity"
        >
          <Sparkles className="w-4 h-4" />
          Design Workflow
        </Link>
      </div>

      {/* Autonomous Task Launcher */}
      <section className="rounded-2xl border border-indigo-500/20 bg-gradient-to-br from-white via-white to-indigo-50/50 dark:from-slate-900 dark:via-slate-900 dark:to-indigo-950/20 p-6 shadow-sm">
        <div className="flex items-center gap-2 mb-3">
          <Zap className="w-4 h-4 text-indigo-500" />
          <h2 className="text-sm font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400">
            Autonomous Multi-Agent Launchpad
          </h2>
        </div>

        <form onSubmit={handleLaunch} className="space-y-4">
          <textarea
            rows={3}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe a complex objective for your Planner, Research, Analysis, Writer & Reviewer agents..."
            className="w-full rounded-xl border border-slate-200 dark:border-slate-700/80 bg-white dark:bg-slate-950 p-4 text-sm text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-none"
          />

          <div className="flex flex-wrap gap-2">
            {EXAMPLE_PROMPTS.map((sample, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => setPrompt(sample)}
                className="text-xs px-2.5 py-1 rounded-full border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 text-slate-600 dark:text-slate-400 hover:border-indigo-500/40 hover:text-indigo-500 transition-colors truncate max-w-xs"
              >
                Sample {idx + 1}: {sample.slice(0, 46)}...
              </button>
            ))}
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs text-rose-500 flex items-center justify-between gap-3">
              <span>{error}</span>
              <Link to="/settings" className="underline font-medium shrink-0">
                Configure API Key
              </Link>
            </div>
          )}

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-1">
            <div className="flex flex-wrap items-center gap-4">
              <select
                value={selectedWorkflowId}
                onChange={(e) => setSelectedWorkflowId(e.target.value)}
                className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                {workflows.map((wf) => (
                  <option key={wf.id} value={wf.id}>
                    {wf.name}
                  </option>
                ))}
              </select>

              <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={requireApproval}
                  onChange={(e) => setRequireApproval(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                <ShieldCheck className="w-3.5 h-3.5 text-amber-500" />
                Require human approval checkpoint
              </label>
            </div>

            <button
              type="submit"
              disabled={launching || prompt.trim().length < 5}
              className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium shadow-md shadow-indigo-500/20 transition-all disabled:opacity-50"
            >
              <Play className="w-4 h-4 fill-current" />
              {launching ? 'Dispatching Agents...' : 'Execute Workflow'}
            </button>
          </div>
        </form>
      </section>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Total Executions"
          value={usage?.total_executions ?? 0}
          subtitle={`${usage?.awaiting_approval_executions ?? 0} awaiting approval`}
          icon={Activity}
          accent="indigo"
        />
        <MetricCard
          title="Completion Rate"
          value={
            usage && usage.total_executions > 0
              ? `${Math.round((usage.completed_executions / usage.total_executions) * 100)}%`
              : '—'
          }
          subtitle={`${usage?.completed_executions ?? 0} completed runs`}
          icon={CheckCircle2}
          accent="emerald"
        />
        <MetricCard
          title="Active Agents"
          value={agents.length}
          subtitle="Specialized + custom nodes"
          icon={Bot}
          accent="cyan"
        />
        <MetricCard
          title="Estimated Cost"
          value={`$${(usage?.total_cost_usd ?? 0).toFixed(4)}`}
          subtitle={`${(usage?.total_tokens ?? 0).toLocaleString()} tokens used`}
          icon={Coins}
          accent="amber"
        />
      </div>

      {/* Recent Executions + Agent Roster */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
              Recent Workflow Executions
            </h3>
            <Link to="/executions" className="text-xs text-indigo-500 hover:underline">
              View all
            </Link>
          </div>

          {executions.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400 py-8 text-center">
              No executions yet. Launch your first autonomous multi-agent workflow above.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {executions.map((exc) => (
                <Link
                  key={exc.id}
                  to={`/executions/${exc.id}`}
                  className="flex items-center justify-between py-3 px-2 -mx-2 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
                >
                  <div className="min-w-0 pr-4">
                    <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                      {exc.input_prompt}
                    </p>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 font-mono">
                      {exc.total_tokens.toLocaleString()} tokens ·{' '}
                      {exc.duration_ms ? `${(exc.duration_ms / 1000).toFixed(1)}s` : 'in progress'}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 shrink-0">
                    <StatusBadge status={exc.status} />
                    <ArrowUpRight className="w-4 h-4 text-slate-400" />
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
              Agent Workforce
            </h3>
            <Link to="/agents" className="text-xs text-indigo-500 hover:underline">
              Configure
            </Link>
          </div>
          <div className="space-y-3">
            {agents.slice(0, 6).map((agent) => (
              <div
                key={agent.id}
                className="flex items-center justify-between p-2.5 rounded-lg border border-slate-100 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60"
              >
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-slate-900 dark:text-white truncate">
                    {agent.name}
                  </p>
                  <p className="text-[11px] font-mono text-slate-500 dark:text-slate-400 uppercase">
                    {agent.role} · {agent.available_tools.length} tools
                  </p>
                </div>
                <StatusBadge status={agent.status} />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
