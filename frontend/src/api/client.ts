import type {
  Agent,
  AuthResponse,
  ProviderConfig,
  UsageSummary,
  User,
  Workflow,
  WorkflowExecution,
  WorkflowExecutionDetail,
} from '../types';

const API_BASE = import.meta.env.VITE_API_BASE_URL
  ? `${import.meta.env.VITE_API_BASE_URL}/api`
  : '/api';

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(message: string, status: number, code = 'api_error') {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function getToken(): string | null {
  return localStorage.getItem('agentflow_token');
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 204) {
    return undefined as T;
  }

  const text = await res.text();
  const data = text ? JSON.parse(text) : null;

  if (!res.ok) {
    const errMsg = data?.error?.message || data?.detail || `Request failed (${res.status})`;
    const errCode = data?.error?.code || 'api_error';
    if (res.status === 401 && !path.startsWith('/auth/login')) {
      localStorage.removeItem('agentflow_token');
    }
    throw new ApiError(errMsg, res.status, errCode);
  }

  return data as T;
}

export const api = {
  auth: {
    register: (payload: { email: string; full_name: string; password: string }) =>
      request<AuthResponse>('/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
    login: (payload: { email: string; password: string }) =>
      request<AuthResponse>('/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
    logout: () => request<void>('/auth/logout', { method: 'POST' }),
    me: () => request<User>('/auth/me'),
  },
  agents: {
    list: () => request<Agent[]>('/agents'),
    create: (payload: Partial<Agent>) =>
      request<Agent>('/agents', { method: 'POST', body: JSON.stringify(payload) }),
    update: (id: string, payload: Partial<Agent>) =>
      request<Agent>(`/agents/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
    remove: (id: string) => request<void>(`/agents/${id}`, { method: 'DELETE' }),
  },
  workflows: {
    list: () => request<Workflow[]>('/workflows'),
    get: (id: string) => request<Workflow>(`/workflows/${id}`),
    create: (payload: {
      name: string;
      description: string;
      graph_definition: Workflow['graph_definition'];
      config: Workflow['config'];
    }) => request<Workflow>('/workflows', { method: 'POST', body: JSON.stringify(payload) }),
    update: (id: string, payload: Partial<Workflow>) =>
      request<Workflow>(`/workflows/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
    remove: (id: string) => request<void>(`/workflows/${id}`, { method: 'DELETE' }),
    execute: (
      id: string,
      payload: {
        input_prompt: string;
        require_human_approval?: boolean;
        provider?: string;
        model_name?: string;
      }
    ) => request<WorkflowExecution>(`/workflows/${id}/execute`, { method: 'POST', body: JSON.stringify(payload) }),
  },
  executions: {
    list: (limit = 50) => request<WorkflowExecution[]>(`/executions?limit=${limit}`),
    get: (id: string) => request<WorkflowExecutionDetail>(`/executions/${id}`),
    quickRun: (payload: {
      input_prompt: string;
      workflow_id?: string;
      require_human_approval?: boolean;
      provider?: string;
      model_name?: string;
    }) => request<WorkflowExecution>('/executions/quick-run', { method: 'POST', body: JSON.stringify(payload) }),
    approve: (id: string, payload: { decision: 'approve' | 'revise' | 'reject'; comment?: string }) =>
      request<WorkflowExecution>(`/executions/${id}/approve`, { method: 'POST', body: JSON.stringify(payload) }),
    retry: (id: string) => request<WorkflowExecution>(`/executions/${id}/retry`, { method: 'POST' }),
    cancel: (id: string) => request<WorkflowExecution>(`/executions/${id}/cancel`, { method: 'POST' }),
    remove: (id: string) => request<void>(`/executions/${id}`, { method: 'DELETE' }),
    exportMarkdown: async (id: string): Promise<string> => {
      const token = getToken();
      const res = await fetch(`${API_BASE}/executions/${id}/export`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new ApiError('Failed to export report', res.status);
      return res.text();
    },
  },
  settings: {
    listProviders: () => request<ProviderConfig[]>('/settings/providers'),
    upsertProvider: (payload: {
      provider: 'gemini' | 'openai';
      model_name: string;
      api_key?: string;
      base_url?: string;
      is_default: boolean;
    }) => request<ProviderConfig>('/settings/providers', { method: 'PUT', body: JSON.stringify(payload) }),
    deleteProviderKey: (provider: 'gemini' | 'openai') =>
      request<void>(`/settings/providers/${provider}`, { method: 'DELETE' }),
  },
  usage: {
    summary: () => request<UsageSummary>('/usage/summary'),
  },
};

export function buildExecutionWsUrl(executionId: string): string {
  const token = getToken() || '';
  const explicitWs = import.meta.env.VITE_WS_BASE_URL;
  if (explicitWs) {
    return `${explicitWs}/api/ws/executions/${executionId}?token=${encodeURIComponent(token)}`;
  }
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}/api/ws/executions/${executionId}?token=${encodeURIComponent(token)}`;
}
