import type { RunStatus } from '@/lib/types';

export type BadgeVariant = 'success' | 'error' | 'warning' | 'info' | 'default';

export const runStatusMap: Record<RunStatus, { label: string; variant: BadgeVariant }> = {
  pending: { label: '排队中', variant: 'warning' },
  running: { label: '执行中', variant: 'info' },
  passed: { label: '通过', variant: 'success' },
  failed: { label: '失败', variant: 'error' },
  cancelled: { label: '已取消', variant: 'default' },
  error: { label: '异常', variant: 'error' },
};

export const failureTypeMap: Record<string, { label: string; variant: BadgeVariant }> = {
  code_defect: { label: '代码缺陷', variant: 'error' },
  env_issue: { label: '环境不可达', variant: 'warning' },
  data_issue: { label: '数据问题', variant: 'info' },
  api_change: { label: '接口变更', variant: 'warning' },
  locator_failed: { label: '定位失败', variant: 'error' },
  element_timeout: { label: '元素超时', variant: 'error' },
  assert_mismatch: { label: '断言不符', variant: 'error' },
  page_error: { label: '页面异常', variant: 'warning' },
};

export function formatDateTime(value?: string | null): string {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '-';
  return date.toLocaleString('zh-CN', { hour12: false });
}

export function formatDate(value?: string | null): string {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '-';
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

export function formatDuration(ms?: number | null): string {
  if (!ms || ms <= 0) return '-';
  if (ms < 1000) return `${ms}ms`;
  const seconds = ms / 1000;
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  const minutes = Math.floor(seconds / 60);
  return `${minutes}m ${Math.round(seconds % 60)}s`;
}

export function formatRelative(value?: string | null): string {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '-';
  const diff = Date.now() - date.getTime();
  if (diff < 60_000) return '刚刚';
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`;
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`;
  return `${Math.floor(diff / 86_400_000)} 天前`;
}
