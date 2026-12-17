import { BarChart3, Clock, Coins, Cpu } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '../api/client';
import { MetricCard } from '../components/common/MetricCard';
import type { UsageSummary } from '../types';

export function UsagePage() {
  const [usage, setUsage] = useState<UsageSummary | null>(null);

  useEffect(() => {
    api.usage.summary().then(setUsage).catch(() => {});
  }, []);

  if (!usage) {
    return <div className="p-8 text-center text-sm text-slate-500">Loading usage analytics...</div>;
  }

  const maxAgentTokens = Math.max(1, ...usage.by_agent.map((a) => a.tokens));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          Usage & Telemetry
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Monitor token consumption, estimated LLM spend, and per-agent latency across workflows.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Total Tokens"
          value={usage.total_tokens.toLocaleString()}
          subtitle={`${usage.prompt_tokens.toLocaleString()} in / ${usage.completion_tokens.toLocaleString()} out`}
          icon={Cpu}
          accent="indigo"
        />
        <MetricCard
          title="Total Spend"
          value={`$${usage.total_cost_usd.toFixed(4)}`}
          subtitle="Estimated USD across providers"
          icon={Coins}
          accent="amber"
        />
        <MetricCard
          title="Avg Duration"
          value={`${(usage.avg_duration_ms / 1000).toFixed(2)}s`}
          subtitle={`${usage.total_executions} total runs`}
          icon={Clock}
          accent="cyan"
        />
        <MetricCard
          title="Failed Runs"
          value={usage.failed_executions}
          subtitle={`${usage.completed_executions} succeeded`}
          icon={BarChart3}
          accent="emerald"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-6 space-y-4">
          <h2 className="text-sm font-semibold">Token Breakdown by Agent Role</h2>
          {usage.by_agent.length === 0 ? (
            <p className="text-xs text-slate-500 py-6">No agent invocations recorded yet.</p>
          ) : (
            <div className="space-y-3">
              {usage.by_agent.map((item) => {
                const pct = Math.max(4, Math.round((item.tokens / maxAgentTokens) * 100));
                return (
                  <div key={item.agent_role} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="font-mono uppercase font-medium">{item.agent_role}</span>
                      <span className="font-mono text-slate-500">
                        {item.tokens.toLocaleString()} tok · {item.calls} calls · ${item.cost_usd.toFixed(4)}
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-cyan-500"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-6 space-y-4">
          <h2 className="text-sm font-semibold">Daily Execution Volume</h2>
          {usage.recent_daily.length === 0 ? (
            <p className="text-xs text-slate-500 py-6">No daily telemetry yet.</p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {usage.recent_daily.map((day) => (
                <div key={day.date} className="py-2.5 flex items-center justify-between text-xs">
                  <span className="font-mono text-slate-600 dark:text-slate-300">{day.date}</span>
                  <div className="flex items-center gap-4 font-mono">
                    <span>{day.runs} runs</span>
                    <span>{day.tokens.toLocaleString()} tok</span>
                    <span className="text-emerald-500">${day.cost_usd.toFixed(4)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
