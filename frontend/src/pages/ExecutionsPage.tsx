import { ArrowUpRight, RefreshCw, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { StatusBadge } from '../components/common/StatusBadge';
import type { WorkflowExecution } from '../types';

export function ExecutionsPage() {
  const navigate = useNavigate();
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);
  const [filter, setFilter] = useState('all');

  const load = () => api.executions.list(100).then(setExecutions).catch(() => {});

  useEffect(() => {
    load();
  }, []);

  const filtered = executions.filter((e) => (filter === 'all' ? true : e.status === filter));

  const handleRetry = async (id: string) => {
    const updated = await api.executions.retry(id);
    navigate(`/executions/${updated.id}`);
  };

  const handleDelete = async (id: string) => {
    await api.executions.remove(id);
    await load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Execution History
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Audit past runs, inspect individual agent outputs, and retry failed workflows.
          </p>
        </div>

        <select
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2"
        >
          <option value="all">All Statuses</option>
          <option value="running">Running</option>
          <option value="awaiting_approval">Awaiting Approval</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-950/60 border-b border-slate-200 dark:border-slate-800 text-xs uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Task Prompt</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Tokens</th>
                <th className="px-4 py-3">Duration</th>
                <th className="px-4 py-3">Started</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500 text-sm">
                    No executions match this filter.
                  </td>
                </tr>
              ) : (
                filtered.map((exc) => (
                  <tr key={exc.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                    <td className="px-4 py-3 max-w-md">
                      <Link
                        to={`/executions/${exc.id}`}
                        className="font-medium text-slate-900 dark:text-slate-100 hover:text-indigo-500 line-clamp-1"
                      >
                        {exc.input_prompt}
                      </Link>
                      <span className="text-[11px] font-mono text-slate-400">{exc.id.slice(0, 8)}</span>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={exc.status} />
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">{exc.total_tokens.toLocaleString()}</td>
                    <td className="px-4 py-3 font-mono text-xs">
                      {exc.duration_ms != null ? `${(exc.duration_ms / 1000).toFixed(1)}s` : '—'}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {new Date(exc.started_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {(exc.status === 'failed' || exc.status === 'cancelled') && (
                          <button
                            onClick={() => handleRetry(exc.id)}
                            title="Retry from last checkpoint"
                            className="p-1.5 rounded-md text-amber-500 hover:bg-amber-500/10"
                          >
                            <RefreshCw className="w-4 h-4" />
                          </button>
                        )}
                        <Link
                          to={`/executions/${exc.id}`}
                          className="p-1.5 rounded-md text-indigo-500 hover:bg-indigo-500/10"
                          title="Inspect execution"
                        >
                          <ArrowUpRight className="w-4 h-4" />
                        </Link>
                        <button
                          onClick={() => handleDelete(exc.id)}
                          title="Delete record"
                          className="p-1.5 rounded-md text-slate-400 hover:text-rose-500 hover:bg-rose-500/10"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
