import type { ReactNode } from 'react';

const STATUS_STYLES: Record<string, string> = {
  completed:
    'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20',
  approved:
    'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20',
  running:
    'bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border-indigo-500/25',
  awaiting_approval:
    'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/25',
  pending:
    'bg-slate-500/10 text-slate-600 dark:text-slate-400 border-slate-500/20',
  idle: 'bg-slate-500/10 text-slate-600 dark:text-slate-400 border-slate-500/20',
  failed: 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/25',
  rejected: 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/25',
  cancelled: 'bg-slate-500/10 text-slate-500 dark:text-slate-400 border-slate-500/20',
  error: 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/25',
};

const DOT_COLORS: Record<string, string> = {
  completed: 'bg-emerald-500',
  approved: 'bg-emerald-500',
  running: 'bg-indigo-500 animate-pulse',
  awaiting_approval: 'bg-amber-500 animate-pulse',
  failed: 'bg-rose-500',
  error: 'bg-rose-500',
  rejected: 'bg-rose-500',
};

export function StatusBadge({ status, extra }: { status: string; extra?: ReactNode }) {
  const style = STATUS_STYLES[status] || STATUS_STYLES.pending;
  const dot = DOT_COLORS[status] || 'bg-slate-400';
  const label = status.replace(/_/g, ' ');
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border capitalize ${style}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${dot}`} />
      {label}
      {extra}
    </span>
  );
}
