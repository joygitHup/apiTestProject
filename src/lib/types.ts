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
  kind: 'api' | 'ui';
  mode: 'ast' | 'code';
  ui_config?: UiConfig;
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

/** UI 用例执行配置：浏览器矩阵、视口与页面基地址。 */
export interface UiConfig {
  browsers?: BrowserName[];
  viewport?: { width?: number; height?: number };
  headless?: boolean;
  base_url?: string;
  step_timeout?: number;
  navigation_timeout?: number;
  /** 登录态复用：'' 关闭、'auto' 读会话目录默认文件、其他为文件路径 */
  storage_state?: string;
}

export type BrowserName = 'chromium' | 'firefox' | 'webkit';

export type LocatorType =
  | 'css'
  | 'xpath'
  | 'text'
  | 'role'
  | 'placeholder'
  | 'label'
  | 'testid'
  | 'title'
  | 'alt';

export interface UiLocator {
  type: LocatorType;
  value: string;
  name?: string;
  exact?: boolean;
}

export interface UiElementHitStats {
  total?: number;
  fallback?: number;
  by_index?: Record<string, number>;
  last_hit_at?: string;
}

export interface UiElementHealthDetail {
  url?: string;
  browser?: string;
  matched_index?: number;
  matched_count?: number;
  visible?: boolean;
  elapsed_ms?: number;
  navigation_error?: string;
  message?: string;
  checked_at?: string;
}

export interface UiElement {
  id: number;
  project: number;
  project_name: string;
  name: string;
  page: string;
  locators: UiLocator[];
  locator_count: number;
  locator_types: string[];
  description: string;
  tags: string[];
  /** 巡检入口地址，定时巡检与「巡检」按钮默认使用 */
  health_url?: string;
  hit_stats?: UiElementHitStats;
  fallback_rate?: number;
  health_status?: 'unknown' | 'healthy' | 'broken';
  health_status_label?: string;
  health_checked_at?: string | null;
  health_detail?: UiElementHealthDetail;
  created_at: string;
  updated_at: string;
}

/** 元素被用例步骤引用的位置，用于删除前的影响面确认 */
export interface UiElementUsage {
  case_id: number;
  case_name: string;
  case_kind: string;
  field: string;
  field_label: string;
  index: number;
  step_name: string;
}

export interface UiElementUsageList {
  count: number;
  items: UiElementUsage[];
}

export interface UiElementHealthResult {
  healthy: boolean;
  detail: UiElementHealthDetail;
  element: UiElement;
}

export interface UiProbeCandidate {
  index: number;
  locator: UiLocator;
  description: string;
  matched: boolean;
  count: number;
  visible: boolean;
  tag: string;
  text: string;
  error: string;
}

export interface UiProbeResult {
  url: string;
  final_url: string;
  title: string;
  browser: string;
  elapsed_ms: number;
  navigation_error: string;
  results: UiProbeCandidate[];
}

export type UiAction =
  | 'goto'
  | 'reload'
  | 'back'
  | 'forward'
  | 'click'
  | 'fill'
  | 'select'
  | 'check'
  | 'uncheck'
  | 'hover'
  | 'press'
  | 'wait'
  | 'wait_for'
  | 'scroll'
  | 'screenshot'
  | 'upload'
  | 'save_state'
  | 'expect'
  | 'extract';

export interface UiTarget {
  element_id?: number;
  locator?: UiLocator;
  locators?: UiLocator[];
}

export interface UiAssertion {
  type: string;
  op?: string;
  expected?: unknown;
  name?: string;
}

/** UI 步骤 AST：与 engine/ui_runtime.py 的动作语义一一对应。 */
export interface UiStep {
  action: UiAction | string;
  name?: string;
  url?: string;
  path?: string;
  wait_until?: string;
  target?: UiTarget;
  value?: unknown;
  label?: string;
  key?: string;
  ms?: number;
  files?: string[];
  full_page?: boolean;
  source?: string;
  attribute?: string;
  state?: string;
  assert?: UiAssertion;
  wait_before?: number;
  retry?: number;
  repeat?: number;
  timeout?: number;
  when?: string;
}

/** 步骤试运行的单步结果 */
export interface UiDryRunStepResult {
  index: number;
  action: string;
  name: string;
  status: 'passed' | 'failed';
  duration_ms: number;
  message: string;
}

export interface UiDryRunResult {
  browser: string;
  passed: boolean;
  message: string;
  elapsed_ms: number;
  results: UiDryRunStepResult[];
  /** 失败截图，data:image/png;base64 前缀 */
  screenshot: string;
  variables: Record<string, string | number | boolean>;
}

/** Playwright 代码导入结果 */
export interface UiCodeImportResult {
  steps: UiStep[];
  warnings: string[];
  total: number;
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
  case_kind?: string;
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
  case_kinds?: Array<'api' | 'ui'>;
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
  case_kinds: Array<'api' | 'ui'>;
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

/** UI 执行时的单步结果（正式执行落库，报告可查看失败停在第几步） */
export interface UiStepResultEntry {
  action: string;
  name: string;
  status: 'passed' | 'failed';
  duration_ms: number;
  message: string;
}

/** 按浏览器分组的步骤结果 */
export interface UiStepResultGroup {
  browser: string;
  steps: UiStepResultEntry[];
}

/** 执行分组口径：API/UI 各自的用例数、并发与耗时 */
export interface RunGroupStat {
  name: string;
  cases: number;
  workers: number;
  elapsed_ms: number;
}

export interface CaseResult {
  id: number;
  run: number;
  case: number | null;
  case_name: string;
  module: string;
  case_priority: string;
  case_kind?: string;
  status: RunStatus;
  duration_ms: number;
  error_message: string;
  failure_type: string;
  /** UI 逐步执行结果，按浏览器分组 */
  steps: UiStepResultGroup[];
  /** 跨浏览器矩阵：{chromium: 'passed', webkit: 'failed'}，仅 UI 用例有值 */
  browser_results?: Record<string, RunStatus | string>;
  /** 首轮失败、自动重跑通过 */
  flaky?: boolean;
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

/** UI 用例失败产物：失败截图 / trace / 录屏，按浏览器区分。 */
export interface CaseArtifact {
  id: number;
  run: number;
  case_result: number | null;
  case_id: number | null;
  case_name: string;
  browser: string;
  kind: 'screenshot' | 'trace' | 'video';
  size: number;
  created_at: string;
  url: string;
}

export interface CaseArtifactList {
  browsers: string[];
  results: CaseArtifact[];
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
