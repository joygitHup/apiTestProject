/** 与后端 DRF 接口对应的数据类型。 */

export interface User {
  id: number;
  username: string;
  name: string;
  display_name: string;
  email: string;
  phone?: string;
  avatar?: string;
  role: number | null;
  role_name?: string;
  role_code?: string;
  permissions?: string[];
  is_platform_admin?: boolean;
  is_active?: boolean;
  last_active_at?: string | null;
  date_joined?: string;
}

export interface Role {
  id: number;
  code: string;
  name: string;
  description: string;
  permissions: string[];
  is_system?: boolean;
  user_count?: number;
}

export interface CapabilityGroup {
  module: string;
  items: Array<{ code: string; label: string }>;
}

export interface Project {
  id: number;
  name: string;
  code: string;
  description: string;
  status: 'active' | 'archived';
  owner?: number | null;
  owner_detail?: User | null;
  api_count: number;
  case_count: number;
  member_count: number;
  environment_count: number;
  created_at: string;
  updated_at: string;
}

export interface ProjectMember {
  id: number;
  project: number;
  user: number;
  user_detail?: User;
  role: string;
  joined_at: string;
}

export interface Environment {
  id: number;
  project: number;
  project_name: string;
  name: string;
  label: string;
  base_url: string;
  timeout: number;
  verify_ssl: boolean;
  auth_type: string;
  default_headers: Record<string, unknown>;
  description: string;
  is_active: boolean;
  variable_count: number;
  created_at: string;
  updated_at: string;
}

export interface EnvironmentVariable {
  id: number;
  environment: number;
  key: string;
  scope: string;
  is_secret: boolean;
  display_value: string;
  description: string;
  created_at: string;
  updated_at: string;
}

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export interface ApiDefinition {
  id: number;
  project: number;
  project_name: string;
  name: string;
  method: HttpMethod;
  path: string;
  group: string;
  tags: string[];
  status: 'active' | 'deprecated';
  description: string;
  headers: Record<string, unknown>;
  query_params: Record<string, unknown>;
  body_template: Record<string, unknown>;
  auth_type: string;
  source: 'manual' | 'swagger';
  created_at: string;
  updated_at: string;
}

export interface Assertion {
  type:
    | 'status_code'
    | 'jsonpath'
    | 'header'
    | 'response_time'
    | 'contains'
    | 'json_schema'
    | 'regex'
    | 'xpath';
  op?: string;
  expected?: unknown;
  expr?: string;
  name?: string;
  pattern?: string;
  schema?: Record<string, unknown>;
  /** 期望值为空（或数据行无该字段）时跳过该校验 */
  skip_if_empty?: boolean;
}

export interface AstStep {
  name?: string;
  method?: HttpMethod;
  path?: string;
  api_id?: number;
  headers?: Record<string, string>;
  params?: Record<string, string | number>;
  json?: unknown;
  assertions?: Assertion[];
  extract?: Array<{ name: string; source?: string; expr: string }>;
  wait_before?: number;
  retry?: number;
  repeat?: number;
  when?: string;
}

export interface TestCase {
  id: number;
  project: number;
  project_name: string;
  name: string;
  module: string;
  priority: 'P0' | 'P1' | 'P2' | 'P3';
  status: 'active' | 'disabled';
  tags: string[];
  description: string;
  mode: 'ast' | 'code';
  steps: AstStep[];
  setup_steps?: AstStep[];
  teardown_steps?: AstStep[];
  variables: Record<string, unknown>;
  code: string;
  data_set: number | null;
  data_set_name?: string | null;
  data_driven: boolean;
  version: number;
  step_count: number;
  primary_api?: { id: number; name: string; method: string; path: string } | null;
  review_status?: 'pending' | 'approved' | 'rejected';
  reviewed_by_name?: string;
  reviewed_at?: string | null;
  review_remark?: string;
  last_run_at?: string | null;
  last_status?: string;
  last_pass_rate?: number | null;
  created_at: string;
  updated_at: string;
}

export interface DataSet {
  id: number;
  project: number;
  project_name: string;
  name: string;
  source: 'yaml' | 'json' | 'excel' | 'csv' | 'database';
  description: string;
  version: number;
  version_label: string;
  columns: string[];
  rows_count: number;
  columns_count: number;
  bound_cases: number;
  created_at: string;
  updated_at: string;
}

export interface SuiteCaseItem {
  id: number;
  case: number;
  case_name: string;
  module: string;
  priority: string;
  order: number;
}

export interface TestSuite {
  id: number;
  project: number;
  project_name: string;
  name: string;
  description: string;
  environment: number | null;
  environment_name?: string | null;
  schedule_cron: string;
  enabled: boolean;
  is_parallel: boolean;
  max_parallel: number;
  stop_on_failure: boolean;
  rerun_failures: number;
  tags: string[];
  last_run_at?: string | null;
  last_status?: string;
  next_run_at?: string | null;
  case_count: number;
  case_items?: SuiteCaseItem[];
  created_at: string;
  updated_at: string;
}

export type RunStatus =
  | 'pending'
  | 'running'
  | 'passed'
  | 'failed'
  | 'cancelled'
  | 'error';

export interface TestRun {
  id: number;
  code: string;
  project: number;
  project_name: string;
  suite: number | null;
  suite_name?: string | null;
  environment: number | null;
  environment_name?: string | null;
  name: string;
  trigger: 'manual' | 'cron' | 'ci';
  status: RunStatus;
  total: number;
  passed: number;
  failed: number;
  skipped: number;
  error_count: number;
  pass_rate: number;
  duration_ms: number;
  started_at?: string | null;
  finished_at?: string | null;
  triggered_by_name?: string;
  assignee?: number | null;
  assignee_name?: string;
  remark?: string;
  options: Record<string, unknown>;
  error_message: string;
  created_at: string;
}

export interface CaseResult {
  id: number;
  run: number;
  case: number | null;
  case_name: string;
  module: string;
  case_priority: string;
  status: RunStatus;
  duration_ms: number;
  error_message: string;
  failure_type: string;
  steps: unknown[];
  order: number;
}

export interface Report {
  id: number;
  run: number;
  format: string;
  storage: string;
  object_key: string;
  size: number;
  download_url: string | null;
  created_at: string;
}

export interface TestRunDetail extends TestRun {
  case_results: CaseResult[];
  report?: Report | null;
}

export interface NotificationChannel {
  id: number;
  project: number | null;
  project_name?: string;
  type: 'wechat_work' | 'dingtalk' | 'email' | 'webhook';
  name: string;
  target: string;
  webhook_url: string;
  enabled: boolean;
  events: string[];
  event_choices?: string[];
  trigger_filter: string[];
  trigger_choices?: { value: string; label: string }[];
  min_interval_minutes: number;
  template?: string;
  mention_owner?: boolean;
  created_at: string;
  updated_at: string;
}

export interface NotificationLog {
  id: number;
  run: number | null;
  channel: number | null;
  channel_name: string;
  recipients: string;
  subject: string;
  status: 'success' | 'failed';
  status_label: string;
  trigger: 'auto' | 'manual';
  trigger_label: string;
  attachment: string;
  error_message: string;
  created_by: number | null;
  created_by_name: string;
  created_at: string;
}

export interface MockRule {
  id: number;
  project: number;
  project_name?: string;
  name: string;
  method: HttpMethod;
  path: string;
  match_type: 'exact' | 'prefix' | 'regex';
  status_code: number;
  headers: Record<string, string>;
  body: unknown;
  delay_ms: number;
  priority: number;
  enabled: boolean;
  description: string;
}

export interface AuditLog {
  id: number;
  username: string;
  action: string;
  action_code: string;
  target_type: string;
  target_id: string;
  target_name: string;
  ip: string | null;
  created_at: string;
}

export interface DashboardSummary {
  stats: {
    api_total: number;
    case_total: number;
    today_runs: number;
    pass_rate: number;
  };
  trend: Array<{ date: string; passed: number; failed: number }>;
  module_distribution: Array<{ module: string; passed: number; failed: number }>;
  recent_runs: Array<{
    id: string;
    run_id: number;
    suite: string;
    environment: string;
    status: RunStatus;
    pass_rate: number;
    duration_ms: number;
    created_at: string;
  }>;
}

export interface ExecutionSettings {
  default_timeout: number;
  default_retries: number;
  parallel_workers: number;
  report_retention_days: number;
}

export interface SystemSettings {
  execution: ExecutionSettings;
  security: {
    mask_secrets: boolean;
    password_min_length: number;
    session_hours: number;
  };
  notification: {
    notify_on_success: boolean;
    notify_on_failure: boolean;
  };
}

export interface SchedulerStatus {
  workers: Array<{ name: string; status: string }>;
  worker_online: boolean;
  queue_length: number;
  active_runs: number;
  beat_tasks: Array<{ name: string; task: string; schedule: number | null }>;
  scheduled_suites: Array<{
    id: number;
    name: string;
    project: string;
    environment: string | null;
    schedule_cron: string;
    next_run_at: string | null;
    last_run_at: string | null;
    last_status: string;
  }>;
}

export interface CiToken {
  token: string;
  updated_at: string;
}
