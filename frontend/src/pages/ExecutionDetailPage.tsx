import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
  Clock,
  Download,
  MessageSquare,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  StopCircle,
  Wrench,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import Markdown from 'react-markdown';
import { useParams } from 'react-router-dom';
import remarkGfm from 'remark-gfm';
import { api, ApiError, buildExecutionWsUrl } from '../api/client';
import { StatusBadge } from '../components/common/StatusBadge';
import { WorkflowCanvas } from '../components/workflow/WorkflowCanvas';
import type { WSEvent, WorkflowExecutionDetail } from '../types';

export function ExecutionDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [detail, setDetail] = useState<WorkflowExecutionDetail | null>(null);
  const [events, setEvents] = useState<WSEvent[]>([]);
  const [expandedSteps, setExpandedSteps] = useState<Record<string, boolean>>({});
  const [approvalComment, setApprovalComment] = useState('');
  const [acting, setActing] = useState(false);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState<'report' | 'steps' | 'messages'>('report');
  const wsRef = useRef<WebSocket | null>(null);

  const fetchDetail = async () => {
    if (!id) return;
    try {
      const res = await api.executions.get(id);
      setDetail(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load execution');
    }
  };

  useEffect(() => {
    fetchDetail();
  }, [id]);

  // Connect WebSocket for live node & message updates while running or awaiting approval
  useEffect(() => {
    if (!id) return;
    const ws = new WebSocket(buildExecutionWsUrl(id));
    wsRef.current = ws;

    ws.onmessage = (evt) => {
      try {
        const parsed: WSEvent = JSON.parse(evt.data);
        setEvents((prev) => [...prev.slice(-80), parsed]);
        if (
          [
            'node_started',
            'node_completed',
            'node_failed',
            'approval_required',
            'execution_completed',
            'execution_failed',
          ].includes(parsed.event)
        ) {
          fetchDetail();
        }
      } catch {
        // Ignore malformed frame
      }
    };

    const pollTimer = setInterval(() => {
      fetchDetail();
    }, 4000);

    return () => {
      clearInterval(pollTimer);
      ws.close();
    };
  }, [id]);

  const nodeStatuses = useMemo(() => {
    const map: Record<string, string> = {};
    if (!detail) return map;
    for (const step of detail.steps) {
      map[step.node_id] = step.status;
    }
    if (detail.status === 'running' && detail.current_node) {
      map[detail.current_node] = 'running';
    }
    if (detail.status === 'awaiting_approval' && detail.current_node) {
      map[detail.current_node] = 'awaiting_approval';
    }
    return map;
  }, [detail]);

  const pendingCheckpoint = detail?.checkpoints.find((c) => c.status === 'pending');

  const handleApproval = async (decision: 'approve' | 'revise' | 'reject') => {
    if (!id) return;
    setActing(true);
    setError('');
    try {
      await api.executions.approve(id, { decision, comment: approvalComment });
      setApprovalComment('');
      await fetchDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Approval action failed');
    } finally {
      setActing(false);
    }
  };

  const handleRetry = async () => {
    if (!id) return;
    setActing(true);
    try {
      await api.executions.retry(id);
      await fetchDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Retry failed');
    } finally {
      setActing(false);
    }
  };

  const handleCancel = async () => {
    if (!id) return;
    setActing(true);
    try {
      await api.executions.cancel(id);
      await fetchDetail();
    } finally {
      setActing(false);
    }
  };

  const handleDownload = async () => {
    if (!id) return;
    const md = await api.executions.exportMarkdown(id);
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `agentflow-report-${id.slice(0, 8)}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!detail) {
    return (
      <div className="p-8 text-center text-sm text-slate-500">
        {error ? <span className="text-rose-500">{error}</span> : 'Loading execution telemetry...'}
      </div>
    );
  }

  const agentMessages = (detail.state_snapshot?.agent_messages as Array<Record<string, string>>) || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1 min-w-0">
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-white">
              {detail.workflow_name || 'Workflow Execution'}
            </h1>
            <StatusBadge status={detail.status} />
            <span className="text-xs font-mono text-slate-400">#{detail.id.slice(0, 8)}</span>
          </div>
          <p className="text-sm text-slate-600 dark:text-slate-300">{detail.input_prompt}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {detail.status === 'running' && (
            <button
              onClick={handleCancel}
              disabled={acting}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-rose-500/30 text-rose-500 hover:bg-rose-500/10 text-xs font-medium"
            >
              <StopCircle className="w-3.5 h-3.5" />
              Cancel
            </button>
          )}
          {(detail.status === 'failed' || detail.status === 'cancelled') && (
            <button
              onClick={handleRetry}
              disabled={acting}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Retry From Checkpoint
            </button>
          )}
          {detail.final_report && (
            <button
              onClick={handleDownload}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
            >
              <Download className="w-3.5 h-3.5" />
              Export Markdown
            </button>
          )}
        </div>
      </div>

      {/* Metrics Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 px-4 py-3">
          <span className="text-[11px] uppercase text-slate-500">Current Node</span>
          <p className="text-sm font-mono font-semibold mt-0.5">{detail.current_node || '—'}</p>
        </div>
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 px-4 py-3">
          <span className="text-[11px] uppercase text-slate-500">Tokens Used</span>
          <p className="text-sm font-mono font-semibold mt-0.5">{detail.total_tokens.toLocaleString()}</p>
        </div>
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 px-4 py-3">
          <span className="text-[11px] uppercase text-slate-500">Duration</span>
          <p className="text-sm font-mono font-semibold mt-0.5">
            {detail.duration_ms != null ? `${(detail.duration_ms / 1000).toFixed(2)}s` : 'Running...'}
          </p>
        </div>
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 px-4 py-3">
          <span className="text-[11px] uppercase text-slate-500">Est. Cost</span>
          <p className="text-sm font-mono font-semibold mt-0.5">${detail.estimated_cost_usd.toFixed(4)}</p>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs text-rose-500">
          {error}
        </div>
      )}

      {detail.error_message && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/25 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-rose-500 shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-semibold text-rose-500">Execution Error</p>
            <p className="text-xs text-rose-400 mt-1 font-mono">{detail.error_message}</p>
          </div>
        </div>
      )}

      {/* Human Approval Checkpoint Banner */}
      {pendingCheckpoint && (
        <div className="rounded-xl border-2 border-amber-500/50 bg-amber-500/5 p-5 space-y-4">
          <div className="flex items-start gap-3">
            <ShieldAlert className="w-6 h-6 text-amber-500 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-white">
                Human Approval Required: {pendingCheckpoint.title}
              </h2>
              <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
                {pendingCheckpoint.summary}
              </p>
            </div>
          </div>

          {pendingCheckpoint.payload_preview?.draft_excerpt && (
            <div className="p-3 rounded-lg bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs font-mono max-h-40 overflow-y-auto whitespace-pre-wrap">
              {pendingCheckpoint.payload_preview.draft_excerpt}
            </div>
          )}

          <textarea
            rows={2}
            value={approvalComment}
            onChange={(e) => setApprovalComment(e.target.value)}
            placeholder="Optional reviewer note or revision instructions..."
            className="w-full text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 p-2.5"
          />

          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => handleApproval('approve')}
              disabled={acting}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold"
            >
              <Check className="w-3.5 h-3.5" />
              Approve & Continue
            </button>
            <button
              onClick={() => handleApproval('revise')}
              disabled={acting}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Request Writer Revision
            </button>
            <button
              onClick={() => handleApproval('reject')}
              disabled={acting}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-rose-500/40 text-rose-500 hover:bg-rose-500/10 text-xs font-semibold"
            >
              <X className="w-3.5 h-3.5" />
              Reject Run
            </button>
          </div>
        </div>
      )}

      {/* Live React Flow Graph */}
      <WorkflowCanvas graph={detail.graph_definition} nodeStatuses={nodeStatuses} heightClass="h-[320px]" />

      {/* Tabs: Final Report / Step Logs / Agent Communication */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 overflow-hidden">
        <div className="flex border-b border-slate-200 dark:border-slate-800 px-4 gap-6">
          {[
            { key: 'report', label: 'Final Report' },
            { key: 'steps', label: `Agent Steps (${detail.steps.length})` },
            { key: 'messages', label: `Agent Handoffs & Live Feed (${agentMessages.length})` },
          ].map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key as typeof activeTab)}
              className={`py-3 text-xs font-semibold border-b-2 transition-colors ${
                activeTab === tab.key
                  ? 'border-indigo-500 text-indigo-600 dark:text-indigo-400'
                  : 'border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="p-6">
          {activeTab === 'report' && (
            <div>
              {detail.final_report ? (
                <div className="markdown-body">
                  <Markdown remarkPlugins={[remarkGfm]}>{detail.final_report}</Markdown>
                </div>
              ) : (
                <div className="py-12 text-center text-sm text-slate-500">
                  {detail.status === 'running'
                    ? 'Agents are collaborating to produce the final report...'
                    : 'No final report generated yet.'}
                </div>
              )}
            </div>
          )}

          {activeTab === 'steps' && (
            <div className="space-y-3">
              {detail.steps.map((step) => {
                const open = !!expandedSteps[step.id];
                return (
                  <div
                    key={step.id}
                    className="rounded-lg border border-slate-200 dark:border-slate-800 overflow-hidden"
                  >
                    <button
                      onClick={() =>
                        setExpandedSteps((prev) => ({ ...prev, [step.id]: !prev[step.id] }))
                      }
                      className="w-full flex items-center justify-between px-4 py-3 bg-slate-50/60 dark:bg-slate-950/60 text-left"
                    >
                      <div className="flex items-center gap-3">
                        {open ? (
                          <ChevronDown className="w-4 h-4 text-slate-400" />
                        ) : (
                          <ChevronRight className="w-4 h-4 text-slate-400" />
                        )}
                        <div>
                          <span className="text-sm font-semibold">{step.agent_name}</span>
                          <span className="ml-2 text-xs font-mono text-slate-400">
                            attempt #{step.attempt}
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="text-xs font-mono text-slate-500 flex items-center gap-1">
                          <Clock className="w-3 h-3" />
                          {step.duration_ms != null ? `${step.duration_ms}ms` : '—'}
                        </span>
                        <span className="text-xs font-mono text-slate-500">
                          {step.tokens_used} tok
                        </span>
                        <StatusBadge status={step.status} />
                      </div>
                    </button>

                    {open && (
                      <div className="p-4 space-y-3 border-t border-slate-200 dark:border-slate-800 text-xs">
                        {step.tool_calls.length > 0 && (
                          <div>
                            <p className="font-semibold mb-1 flex items-center gap-1 text-indigo-500">
                              <Wrench className="w-3.5 h-3.5" /> Tool Calls
                            </p>
                            <pre className="p-2.5 rounded bg-slate-950 text-slate-200 overflow-x-auto font-mono">
                              {JSON.stringify(step.tool_calls, null, 2)}
                            </pre>
                          </div>
                        )}
                        <div>
                          <p className="font-semibold mb-1 text-slate-500">Structured Output</p>
                          <pre className="p-2.5 rounded bg-slate-950 text-slate-200 overflow-x-auto font-mono max-h-72">
                            {JSON.stringify(step.output_payload, null, 2)}
                          </pre>
                        </div>
                        {step.error_message && (
                          <div className="p-2.5 rounded bg-rose-500/10 text-rose-500 font-mono">
                            {step.error_message}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {activeTab === 'messages' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="space-y-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Inter-Agent Handoffs
                </h3>
                {agentMessages.length === 0 ? (
                  <p className="text-xs text-slate-500">No handoff messages recorded yet.</p>
                ) : (
                  agentMessages.map((msg, idx) => (
                    <div
                      key={idx}
                      className="p-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-950/60"
                    >
                      <div className="flex items-center justify-between text-xs mb-1">
                        <span className="font-semibold text-indigo-500 flex items-center gap-1.5">
                          <MessageSquare className="w-3.5 h-3.5" />
                          {msg.from} ({msg.role})
                        </span>
                        <span className="font-mono text-[10px] text-slate-400">
                          {msg.timestamp ? new Date(msg.timestamp).toLocaleTimeString() : ''}
                        </span>
                      </div>
                      <p className="text-xs text-slate-700 dark:text-slate-300">{msg.summary}</p>
                    </div>
                  ))
                )}
              </div>

              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  WebSocket Event Stream
                </h3>
                <div className="p-3 rounded-lg bg-slate-950 text-slate-300 font-mono text-[11px] h-72 overflow-y-auto space-y-1.5">
                  {events.length === 0 ? (
                    <p className="text-slate-500">Listening on execution WebSocket channel...</p>
                  ) : (
                    events.map((ev, i) => (
                      <div key={i} className="border-b border-slate-800/80 pb-1">
                        <span className="text-indigo-400">[{ev.event}]</span>{' '}
                        <span className="text-slate-400">{JSON.stringify(ev.data)}</span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
