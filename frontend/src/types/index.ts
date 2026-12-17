export type AgentRole = 'planner' | 'research' | 'analysis' | 'writer' | 'reviewer' | 'custom';
export type AgentStatus = 'idle' | 'running' | 'error' | 'disabled';

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Agent {
  id: string;
  user_id: string;
  name: string;
  role: AgentRole;
  description: string;
  system_instructions: string;
  available_tools: string[];
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  status: AgentStatus;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorkflowNodeDef {
  id: string;
  type: 'agent' | 'approval' | 'start' | 'end';
  position: { x: number; y: number };
  data: {
    label?: string;
    role?: string;
    agent_id?: string;
    instructions?: string;
    optional?: boolean;
    [key: string]: unknown;
  };
}

export interface WorkflowEdgeDef {
  id: string;
  source: string;
  target: string;
  label?: string | null;
  condition?: string | null;
}

export interface GraphDefinition {
  nodes: WorkflowNodeDef[];
  edges: WorkflowEdgeDef[];
}

export interface WorkflowConfig {
  require_human_approval: boolean;
  max_revisions: number;
  max_retries: number;
  provider?: string | null;
  model_name?: string | null;
}

export interface Workflow {
  id: string;
  user_id: string;
  name: string;
  description: string;
  graph_definition: GraphDefinition;
  config: WorkflowConfig;
  is_template: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentStep {
  id: string;
  execution_id: string;
  agent_id: string | null;
  node_id: string;
  agent_name: string;
  agent_role: string;
  status: string;
  attempt: number;
  input_payload: Record<string, unknown>;
  output_payload: Record<string, unknown>;
  tool_calls: Array<Record<string, unknown>>;
  tokens_used: number;
  duration_ms: number | null;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface ApprovalCheckpoint {
  id: string;
  execution_id: string;
  node_id: string;
  title: string;
  summary: string;
  payload_preview: {
    draft_excerpt?: string;
    plan_objective?: string;
    insights?: string[];
  };
  status: string;
  reviewer_comment: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface WorkflowExecution {
  id: string;
  workflow_id: string;
  user_id: string;
  input_prompt: string;
  status: 'pending' | 'running' | 'awaiting_approval' | 'completed' | 'failed' | 'cancelled';
  current_node: string | null;
  state_snapshot: Record<string, unknown>;
  final_report: string | null;
  total_tokens: number;
  estimated_cost_usd: number;
  duration_ms: number | null;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface WorkflowExecutionDetail extends WorkflowExecution {
  steps: AgentStep[];
  checkpoints: ApprovalCheckpoint[];
  workflow_name: string;
  graph_definition: GraphDefinition;
}

export interface ProviderConfig {
  provider: 'gemini' | 'openai';
  model_name: string;
  has_api_key: boolean;
  key_hint: string;
  base_url: string;
  is_default: boolean;
  using_server_env: boolean;
  updated_at: string | null;
}

export interface UsageSummary {
  total_executions: number;
  completed_executions: number;
  failed_executions: number;
  awaiting_approval_executions: number;
  total_tokens: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_cost_usd: number;
  avg_duration_ms: number;
  by_agent: Array<{
    agent_role: string;
    tokens: number;
    cost_usd: number;
    calls: number;
  }>;
  recent_daily: Array<{
    date: string;
    tokens: number;
    cost_usd: number;
    runs: number;
  }>;
}

export interface WSEvent {
  event: string;
  timestamp?: string;
  data: Record<string, unknown>;
}
