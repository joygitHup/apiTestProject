'use client';

import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import {
  Search,
  Download,
  RefreshCw,
  RotateCcw,
  ChevronDown,
  ChevronRight,
  CheckCircle2,
  XCircle,
  Ban,
  Loader2,
  Trash2,
  FileDown,
  FileCode2,
  GitCompare,
  Activity,
  ExternalLink,
  Mail,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { EmptyState, ErrorState, LoadingState } from '@/components/data-state';
import { DataPagination } from '@/components/data-pagination';
import { useConfirm } from '@/components/confirm-provider';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { useProjects } from '@/components/project-provider';
import { useApi } from '@/hooks/use-api';
import { useCapability } from '@/lib/capability';
import { readUrlParams, writeUrlParams } from '@/hooks/use-url-filters';
import {
  apiRequest,
  downloadFile,
  fetchObjectUrl,
  type Paginated,
} from '@/lib/api';
import {
  failureTypeMap,
  formatDateTime,
  formatDuration,
  runStatusMap,
} from '@/lib/format';
import type {
  CaseArtifact,
  CaseArtifactList,
  CaseResult,
  DashboardSummary,
  NotificationLog,
  RunGroupStat,
  RunStatus,
  TestRun,
} from '@/lib/types';

const triggerLabels: Record<string, string> = { manual: '手动', cron: '定时', ci: 'CI' };
const triggerColors: Record<string, string> = {
  manual: 'bg-blue-50 text-blue-700 border-blue-200',
  cron: 'bg-purple-50 text-purple-700 border-purple-200',
  ci: 'bg-orange-50 text-orange-700 border-orange-200',
};

interface TrendPoint {
  date: string;
  runs: number;
  passed: number;
  failed: number;
  error_count: number;
  pass_rate: number;
}

interface FlakyItem {
  case_id: number;
  case_name: string;
  module: string;
  runs: number;
  passed: number;
  failed: number;
  skipped: number;
  pass_rate: number;
  flaky_score: number;
  last_status: string;
  last_run_id: number | null;
  last_run_at: string | null;
}

interface CompareChange {
  case_id: number;
  case_name: string;
  module: string;
  baseline_status: string;
  target_status: string;
  regression: boolean;
  fixed: boolean;
}

interface ComparePayload {
  baseline: {
    code: string;
    total: number;
    passed: number;
    failed: number;
    error_count: number;
    skipped: number;
    pass_rate: number;
    duration_ms: number;
  };
  target: ComparePayload['baseline'];
  delta: {
    passed: number;
    failed: number;
    error_count: number;
    skipped: number;
    pass_rate: number;
    duration_ms: number;
  };
  changes: CompareChange[];
}

// 失败分类下拉直接由 failureTypeMap 派生，避免与展示映射两处维护导致漂移
const failureOptions = [
  { value: '', label: '未分类' },
  ...Object.entries(failureTypeMap).map(([value, item]) => ({
    value,
    label: item.label,
  })),
];

function RunCases({ runId }: { runId: number }) {
  const { data, loading, error, refresh } = useApi<CaseResult[]>(`/runs/${runId}/cases/`);
  const can = useCapability();
  const editable = can('run:execute');
  const [savingId, setSavingId] = useState<number | null>(null);

  const updateFailureType = async (result: CaseResult, value: string) => {
    setSavingId(result.id);
    try {
      await apiRequest(`/runs/${runId}/cases/${result.id}/failure-type/`, {
        method: 'PATCH',
        body: { failure_type: value },
      });
      toast.success('失败分类已更新');
      refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '更新失败分类失败');
    } finally {
      setSavingId(null);
    }
  };

  if (loading) return <LoadingState label="加载用例结果..." />;
  if (error) return <ErrorState message={error} />;
  const results = data ?? [];
  if (results.length === 0) return <EmptyState message="暂无用例结果" />;
  return (
    <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
      {results.map((result) => {
        const status = runStatusMap[result.status];
        const failure = failureTypeMap[result.failure_type];
        return (
          <div
            key={result.id}
            className="flex items-start gap-3 rounded border border-slate-200 bg-white p-3"
          >
            {result.status === 'passed' ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
            ) : (
              <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" />
            )}
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-slate-700">{result.case_name}</span>
                {result.case_kind && (
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                      result.case_kind === 'ui'
                        ? 'bg-emerald-50 text-emerald-600'
                        : 'bg-blue-50 text-blue-600'
                    }`}
                  >
                    {result.case_kind === 'ui' ? 'UI' : '接口'}
                  </span>
                )}
                <StatusBadge variant={status.variant}>{status.label}</StatusBadge>
                {result.flaky && (
                  <span
                    className="rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-600"
                    title="首轮失败，自动重跑通过，不计入失败统计"
                  >
                    偶发通过
                  </span>
                )}
                {result.status !== 'passed' &&
                  (editable ? (
                    <select
                      value={result.failure_type || ''}
                      disabled={savingId === result.id}
                      onChange={(event) => updateFailureType(result, event.target.value)}
                      title="人工修正失败分类"
                      className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[11px] text-slate-600 disabled:opacity-50"
                    >
                      {failureOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  ) : (
                    failure && <StatusBadge variant={failure.variant}>{failure.label}</StatusBadge>
                  ))}
                <span className="text-[11px] text-slate-400">
                  {result.module} · {formatDuration(result.duration_ms)}
                </span>
              </div>
              {result.error_message && (
                <p className="mt-1 break-all font-mono text-[11px] text-red-600">
                  {result.error_message.split('\n')[0]}
                </p>
              )}
              {result.browser_results && Object.keys(result.browser_results).length > 0 && (
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] text-slate-400">浏览器矩阵</span>
                  {Object.entries(result.browser_results).map(([browser, browserStatus]) => (
                    <span
                      key={browser}
                      className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                        browserStatus === 'passed'
                          ? 'bg-emerald-50 text-emerald-600'
                          : browserStatus === 'skipped'
                            ? 'bg-slate-100 text-slate-500'
                            : 'bg-red-50 text-red-600'
                      }`}
                      title={runStatusMap[browserStatus as RunStatus]?.label ?? browserStatus}
                    >
                      {browser} · {runStatusMap[browserStatus as RunStatus]?.label ?? browserStatus}
                    </span>
                  ))}
                </div>
              )}
              {result.steps && result.steps.length > 0 && (
                <div className="mt-1.5 space-y-1">
                  {result.steps.map((group) => (
                    <div key={group.browser} className="rounded border border-slate-100">
                      <div className="flex items-center justify-between bg-slate-50/60 px-2 py-1">
                        <span className="font-mono text-[10px] text-slate-500">
                          {group.browser} · 逐步结果
                        </span>
                        <span className="text-[10px] text-slate-400">
                          共 {group.steps.length} 步
                        </span>
                      </div>
                      <div className="max-h-40 overflow-y-auto">
                        {group.steps.map((step, stepIndex) => (
                          <div
                            key={`${group.browser}-${stepIndex}`}
                            className="flex items-center gap-2 border-t border-slate-50 px-2 py-1 text-[11px] first:border-0"
                          >
                            <span className="w-5 shrink-0 text-slate-400">
                              {stepIndex + 1}
                            </span>
                            <span
                              className={`shrink-0 rounded px-1 py-0.5 text-[10px] ${
                                step.status === 'passed'
                                  ? 'bg-emerald-50 text-emerald-600'
                                  : 'bg-red-50 text-red-600'
                              }`}
                            >
                              {step.status === 'passed' ? '通过' : '失败'}
                            </span>
                            <span className="truncate text-slate-600">
                              {step.name || step.action}
                            </span>
                            <span className="ml-auto shrink-0 text-slate-400">
                              {step.duration_ms} ms
                            </span>
                            {step.message && (
                              <span className="max-w-[45%] truncate text-red-600" title={step.message}>
                                {step.message.split('\n')[0]}
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** UI 用例失败产物：按浏览器维度展示截图/trace/录屏，可在平台内直接预览。 */
function RunArtifacts({ runId }: { runId: number }) {
  const { data, loading } = useApi<CaseArtifactList>(`/runs/${runId}/artifacts/`);
  const [thumbs, setThumbs] = useState<Record<number, string>>({});
  const [preview, setPreview] = useState<CaseArtifact | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const results = data?.results ?? [];
  // 已生成的对象地址只在组件卸载时统一释放，避免清理时机早于图片/视频渲染导致 ERR_FILE_NOT_FOUND
  const objectUrlsRef = useRef<string[]>([]);

  useEffect(
    () => () => {
      objectUrlsRef.current.forEach((url) => URL.revokeObjectURL(url));
      objectUrlsRef.current = [];
    },
    []
  );

  useEffect(() => {
    if (results.length === 0) return;
    let cancelled = false;
    results
      .filter((item) => item.kind === 'screenshot')
      .forEach((item) => {
        if (thumbs[item.id]) return;
        fetchObjectUrl(`/runs/${runId}/artifacts/${item.id}/download/`)
          .then((url) => {
            if (cancelled) {
              URL.revokeObjectURL(url);
              return;
            }
            objectUrlsRef.current.push(url);
            setThumbs((prev) => ({ ...prev, [item.id]: url }));
          })
          .catch(() => undefined);
      });
    return () => {
      cancelled = true;
    };
  }, [runId, results, thumbs]);

  useEffect(() => {
    if (!preview || (preview.kind !== 'screenshot' && preview.kind !== 'video')) {
      setPreviewUrl(null);
      return;
    }
    let cancelled = false;
    fetchObjectUrl(`/runs/${runId}/artifacts/${preview.id}/download/`)
      .then((objectUrl) => {
        if (cancelled) {
          URL.revokeObjectURL(objectUrl);
          return;
        }
        objectUrlsRef.current.push(objectUrl);
        setPreviewUrl(objectUrl);
      })
      .catch(() => toast.error('产物加载失败'));
    return () => {
      cancelled = true;
    };
  }, [preview, runId]);

  if (loading || results.length === 0) return null;

  return (
    <div className="mt-3 rounded border border-slate-200 bg-white p-3">
      <div className="mb-2 flex items-center gap-2 text-[11px] text-slate-500">
        <span className="font-medium text-slate-600">UI 失败产物</span>
        <span>浏览器：{data?.browsers.join(' / ') || '-'}</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {results.map((artifact) => (
          <div
            key={artifact.id}
            className="w-40 overflow-hidden rounded border border-slate-200 bg-slate-50"
          >
            {artifact.kind === 'screenshot' ? (
              <button
                type="button"
                onClick={() => setPreview(artifact)}
                className="block w-full"
                title="点击查看大图"
              >
                {thumbs[artifact.id] ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={thumbs[artifact.id]}
                    alt={`${artifact.case_name} 失败截图`}
                    className="h-24 w-full object-cover"
                  />
                ) : (
                  <div className="flex h-24 items-center justify-center text-[11px] text-slate-400">
                    加载中...
                  </div>
                )}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  if (artifact.kind === 'trace') {
                    downloadFile(
                      `/runs/${runId}/artifacts/${artifact.id}/download/`,
                      `trace_${artifact.case_id}_${artifact.browser}.zip`
                    ).catch(() => toast.error('trace 下载失败'));
                  } else {
                    setPreview(artifact);
                  }
                }}
                className="flex h-24 w-full items-center justify-center text-[11px] text-slate-500 hover:bg-slate-100"
              >
                {artifact.kind === 'trace' ? '下载 trace.zip' : '查看录屏'}
              </button>
            )}
            <div className="border-t border-slate-200 bg-white px-2 py-1">
              <p className="truncate text-[11px] text-slate-600" title={artifact.case_name}>
                {artifact.case_name}
              </p>
              <p className="text-[10px] text-slate-400">
                {artifact.browser} · {artifact.kind}
              </p>
            </div>
          </div>
        ))}
      </div>

      <Dialog open={Boolean(preview)} onOpenChange={(value) => !value && setPreview(null)}>
        <DialogContent className="max-w-4xl">
          <DialogHeader>
            <DialogTitle>
              {preview?.case_name} · {preview?.browser}
            </DialogTitle>
          </DialogHeader>
          {preview?.kind === 'screenshot' ? (
            previewUrl ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={previewUrl} alt="失败截图" className="max-h-[70vh] w-full object-contain" />
            ) : (
              <LoadingState label="加载截图..." />
            )
          ) : previewUrl ? (
            <video src={previewUrl} controls className="max-h-[70vh] w-full" />
          ) : (
            <LoadingState label="加载录屏..." />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function CompareDialog({ run, onClose }: { run: TestRun; onClose: () => void }) {  const [baselineId, setBaselineId] = useState('');
  const [data, setData] = useState<ComparePayload | null>(null);
  const [loading, setLoading] = useState(false);
  const candidates = useApi<Paginated<TestRun>>(`/runs/?page_size=50&project=${run.project}`);
  const options = (candidates.data?.results ?? []).filter((item) => item.id !== run.id);

  const compare = async (value: string) => {
    setBaselineId(value);
    if (!value) {
      setData(null);
      return;
    }
    setLoading(true);
    try {
      const payload = await apiRequest<ComparePayload>(
        `/runs/${run.id}/compare/?baseline=${value}`
      );
      setData(payload);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '基线对比失败');
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-w-3xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>基线对比 · {run.code}</DialogTitle>
        </DialogHeader>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">选择基线执行</span>
          <select
            value={baselineId}
            onChange={(event) => compare(event.target.value)}
            className="h-8 min-w-64 rounded-md border border-slate-200 bg-white px-2 text-xs text-slate-700"
          >
            <option value="">请选择...</option>
            {options.map((item) => (
              <option key={item.id} value={item.id}>
                {item.code} · {item.name} · {item.pass_rate}%
              </option>
            ))}
          </select>
          {loading && <Loader2 className="h-4 w-4 animate-spin text-slate-400" />}
        </div>

        {data && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                { label: '通过率', value: `${data.delta.pass_rate > 0 ? '+' : ''}${data.delta.pass_rate}%` },
                { label: '通过数', value: `${data.delta.passed > 0 ? '+' : ''}${data.delta.passed}` },
                { label: '失败数', value: `${data.delta.failed > 0 ? '+' : ''}${data.delta.failed}` },
                {
                  label: '耗时',
                  value: `${data.delta.duration_ms > 0 ? '+' : ''}${Math.round(data.delta.duration_ms / 1000)}s`,
                },
              ].map((item) => (
                <div key={item.label} className="rounded border border-slate-200 bg-slate-50 p-2.5">
                  <p className="text-[11px] text-slate-400">{item.label}</p>
                  <p className="mt-0.5 text-sm font-semibold text-slate-800">{item.value}</p>
                </div>
              ))}
            </div>
            {data.changes.length === 0 ? (
              <EmptyState message="两次执行的用例结果完全一致" />
            ) : (
              <div className="max-h-72 overflow-y-auto rounded border border-slate-200">
                <table className="w-full">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">用例</th>
                      <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">模块</th>
                      <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">基线</th>
                      <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">本次</th>
                      <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">判定</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.changes.map((item) => (
                      <tr key={item.case_id} className="border-t border-slate-100">
                        <td className="px-3 py-2 text-xs text-slate-700">{item.case_name}</td>
                        <td className="px-3 py-2 text-xs text-slate-500">{item.module || '-'}</td>
                        <td className="px-3 py-2 text-xs text-slate-500">
                          {runStatusMap[item.baseline_status as TestRun['status']]?.label ?? '无记录'}
                        </td>
                        <td className="px-3 py-2 text-xs text-slate-500">
                          {runStatusMap[item.target_status as TestRun['status']]?.label ?? '-'}
                        </td>
                        <td className="px-3 py-2">
                          {item.regression ? (
                            <StatusBadge variant="error">回归</StatusBadge>
                          ) : item.fixed ? (
                            <StatusBadge variant="success">已修复</StatusBadge>
                          ) : (
                            <StatusBadge variant="default">状态变化</StatusBadge>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
        <div className="flex justify-end">
          <Button variant="outline" size="sm" onClick={onClose}>
            关闭
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

const RECIPIENTS_KEY = 'apitest:notify:recipients';

function NotifyDialog({ run, onClose }: { run: TestRun; onClose: () => void }) {
  const [recipients, setRecipients] = useState(() => {
    if (typeof window === 'undefined') return '';
    return window.localStorage.getItem(RECIPIENTS_KEY) ?? '';
  });
  const [failedOnly, setFailedOnly] = useState(false);
  const [attachJunit, setAttachJunit] = useState(false);
  const [sending, setSending] = useState(false);
  const logApi = useApi<NotificationLog[]>(`/runs/${run.id}/notifications/`);
  const logs = logApi.data ?? [];
  const status = runStatusMap[run.status];

  const handleSend = async () => {
    const list = recipients
      .split(/[,;\n，；]/)
      .map((item) => item.trim())
      .filter(Boolean);
    if (list.length === 0) {
      toast.error('请填写至少一个收件邮箱');
      return;
    }
    setSending(true);
    try {
      const result = await apiRequest<{ message: string }>(`/runs/${run.id}/notify/`, {
        method: 'POST',
        body: {
          recipients: list,
          failed_only: failedOnly,
          attach_junit: attachJunit,
        },
      });
      window.localStorage.setItem(RECIPIENTS_KEY, list.join(', '));
      toast.success(result.message || '邮件已发送');
      logApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '发送失败');
    } finally {
      setSending(false);
    }
  };

  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            发送执行结果邮件
            {status && <StatusBadge variant={status.variant}>{status.label}</StatusBadge>}
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-4 pt-1">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
            <p className="font-medium text-slate-800">
              {run.code} · {run.name}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              共 {run.total} 条 · 通过 {run.passed} · 失败 {run.failed} · 通过率 {run.pass_rate}% ·
              耗时 {formatDuration(run.duration_ms)}
            </p>
          </div>
          <div>
            <label className="text-sm font-medium text-slate-700">收件邮箱</label>
            <textarea
              className="mt-1.5 h-20 w-full rounded-md border border-slate-200 p-3 font-mono text-xs outline-none focus:border-blue-400"
              placeholder="多个邮箱用逗号、分号或换行分隔，如 qa@company.com, lead@company.com"
              value={recipients}
              onChange={(event) => setRecipients(event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-2">
            <label className="flex items-center gap-2 text-xs text-slate-600">
              <input
                type="checkbox"
                checked={failedOnly}
                onChange={(event) => setFailedOnly(event.target.checked)}
              />
              仅附带失败用例明细
            </label>
            <label className="flex items-center gap-2 text-xs text-slate-600">
              <input
                type="checkbox"
                checked={attachJunit}
                onChange={(event) => setAttachJunit(event.target.checked)}
              />
              附带 JUnit XML 附件
            </label>
          </div>
          {logs.length > 0 && (
            <div className="rounded-md border border-slate-100 bg-slate-50 p-2 text-[11px] text-slate-500">
              <p className="mb-1 font-medium text-slate-600">最近发送记录</p>
              {logs.slice(0, 3).map((log) => (
                <p key={log.id} className="truncate">
                  {formatDateTime(log.created_at)} · {log.trigger_label} ·
                  {log.status === 'success' ? '成功' : '失败'} · {log.recipients}
                </p>
              ))}
            </div>
          )}
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" size="sm" onClick={onClose}>
            关闭
          </Button>
          <Button size="sm" onClick={handleSend} disabled={sending}>
            {sending && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />}
            <Mail className="mr-1.5 h-3.5 w-3.5" />
            发送
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export default function RunsPage() {
  const { selectedId } = useProjects();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [expanded, setExpanded] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [bulkDeleting, setBulkDeleting] = useState(false);
  const [compareRun, setCompareRun] = useState<TestRun | null>(null);
  const [notifyRun, setNotifyRun] = useState<TestRun | null>(null);
  const confirm = useConfirm();
  const can = useCapability();
  const canExecute = can('run:execute');

  const query = useMemo(() => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (selectedId) params.set('project', String(selectedId));
    if (search) params.set('search', search);
    if (statusFilter !== 'ALL') params.set('status', statusFilter);
    return `/runs/?${params.toString()}`;
  }, [selectedId, page, pageSize, search, statusFilter]);

  const runApi = useApi<Paginated<TestRun>>(query);
  const dashboardApi = useApi<DashboardSummary>('/dashboard/summary/');
  const trendApi = useApi<{ days: number; points: TrendPoint[] }>(
    selectedId ? `/runs/trend/?days=14&project=${selectedId}` : '/runs/trend/?days=14'
  );
  const flakyApi = useApi<{ results: FlakyItem[] }>(
    selectedId
      ? `/runs/flaky/?days=14&limit=8&project=${selectedId}`
      : '/runs/flaky/?days=14&limit=8'
  );
  const runs = useMemo(() => runApi.data?.results ?? [], [runApi.data]);

  // 首次进入从 URL 恢复筛选条件，之后把筛选写回 URL
  useEffect(() => {
    const params = readUrlParams(['search', 'status', 'page', 'page_size']);
    if (params.search) setSearch(params.search);
    if (params.status) setStatusFilter(params.status);
    if (params.page) setPage(Number(params.page));
    if (params.page_size) setPageSize(Number(params.page_size));
  }, []);

  useEffect(() => {
    writeUrlParams({
      search,
      status: statusFilter === 'ALL' ? '' : statusFilter,
      page: page > 1 ? page : '',
      page_size: pageSize,
    });
  }, [search, statusFilter, page, pageSize]);

  const failedCount = runs.filter((run) => run.status === 'failed').length;

  const handleCancel = async (run: TestRun) => {
    const confirmed = await confirm({
      title: '取消执行',
      description: `确认取消 ${run.code}？`,
      confirmText: '取消执行',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/runs/${run.id}/cancel/`, { method: 'POST' });
      toast.success('已发送取消请求');
      runApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '取消失败');
    }
  };

  const handleRerun = async (run: TestRun, mode: 'failed' | 'all' = 'failed') => {
    try {
      const result = await apiRequest<{ run_no: string }>(`/runs/${run.id}/rerun/`, {
        method: 'POST',
        body: { mode },
      });
      toast.success(`已创建${mode === 'all' ? '全量' : '失败'}重跑任务 ${result.run_no}`);
      runApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '重跑失败');
    }
  };

  const handleDownload = async (run: TestRun) => {
    try {
      await downloadFile(`/runs/${run.id}/report/download/`, `${run.code}_allure.zip`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '报告下载失败');
    }
  };

  const handleViewReport = async (run: TestRun) => {
    try {
      const data = await apiRequest<{ url: string }>(
        `/runs/${run.id}/report-ticket/`,
        { method: 'POST' }
      );
      window.open(data.url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '报告暂不可查看');
    }
  };

  const handleExportCases = async (run: TestRun) => {
    try {
      await downloadFile(`/runs/${run.id}/cases/export/`, `${run.code}_cases.csv`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '用例结果导出失败');
    }
  };

  const handleJunit = async (run: TestRun) => {
    try {
      await downloadFile(`/runs/${run.id}/junit/`, `${run.code}_junit.xml`);
      toast.success('JUnit 结果已导出');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'JUnit 导出失败');
    }
  };

  const handleDelete = async (run: TestRun) => {
    const confirmed = await confirm({
      title: '删除执行记录',
      description: `确认删除执行记录 ${run.code} 及其报告？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/runs/${run.id}/`, { method: 'DELETE' });
      toast.success('执行记录已删除');
      if (expanded === run.id) setExpanded(null);
      runApi.refresh();
      dashboardApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleBulkDelete = async () => {
    if (selectedIds.length === 0) return;
    const confirmed = await confirm({
      title: '批量删除执行记录',
      description: `确认删除选中的 ${selectedIds.length} 条执行记录？排队中/执行中的记录会自动跳过。`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    setBulkDeleting(true);
    try {
      const result = await apiRequest<{ deleted: number; skipped: number }>(
        '/runs/bulk-delete/',
        { method: 'POST', body: { ids: selectedIds } }
      );
      toast.success(
        `已删除 ${result.deleted} 条${result.skipped ? `，跳过 ${result.skipped} 条` : ''}`
      );
      setSelectedIds([]);
      runApi.refresh();
      dashboardApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '批量删除失败');
    } finally {
      setBulkDeleting(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="执行报告"
        description="查看测试执行记录、用例结果与 Allure 报告"
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              runApi.refresh();
              dashboardApi.refresh();
            }}
          >
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            刷新
          </Button>
        }
      />

      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <p className="text-[11px] text-slate-400">执行总数</p>
          <p className="mt-1 text-xl font-bold text-slate-900">{runApi.data?.count ?? 0}</p>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <p className="text-[11px] text-slate-400">今日执行</p>
          <p className="mt-1 text-xl font-bold text-slate-900">
            {dashboardApi.data?.stats.today_runs ?? 0}
          </p>
        </div>
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4">
          <p className="text-[11px] text-emerald-600">近 7 天通过率</p>
          <p className="mt-1 text-xl font-bold text-emerald-700">
            {dashboardApi.data?.stats.pass_rate ?? 0}%
          </p>
        </div>
        <div className="rounded-lg border border-red-200 bg-red-50 p-4">
          <p className="text-[11px] text-red-600">当前列表失败</p>
          <p className="mt-1 text-xl font-bold text-red-700">{failedCount}</p>
        </div>
        <div className="rounded-lg border border-blue-200 bg-blue-50 p-4">
          <p className="text-[11px] text-blue-600">用例总数</p>
          <p className="mt-1 text-xl font-bold text-blue-700">
            {dashboardApi.data?.stats.case_total ?? 0}
          </p>
        </div>
      </div>

      <div className="mb-3 grid gap-3 lg:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-white p-4 lg:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">近 14 天执行趋势</h3>
            <span className="text-[11px] text-slate-400">通过 / 失败用例数</span>
          </div>
          {trendApi.loading ? (
            <div className="flex h-[180px] items-center justify-center text-xs text-slate-400">
              加载趋势数据...
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={180}>
              <LineChart data={trendApi.data?.points ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 11, fill: '#94a3b8' }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: '#94a3b8' }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0' }}
                />
                <Line
                  type="monotone"
                  dataKey="passed"
                  name="通过"
                  stroke="#10b981"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="failed"
                  name="失败"
                  stroke="#ef4444"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="mb-2 flex items-center gap-1.5">
            <Activity className="h-3.5 w-3.5 text-amber-500" />
            <h3 className="text-sm font-semibold text-slate-900">不稳定用例</h3>
          </div>
          {(flakyApi.data?.results ?? []).length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">
              近 14 天没有既通过又失败的用例
            </p>
          ) : (
            <ul className="space-y-2">
              {(flakyApi.data?.results ?? []).map((item) => (
                <li key={item.case_id} className="rounded border border-slate-100 p-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs text-slate-700" title={item.case_name}>
                      {item.case_name}
                    </span>
                    <span className="shrink-0 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-600">
                      {item.flaky_score}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    {item.module || '未分组'} · 通过 {item.passed} / 失败 {item.failed} · {item.runs} 次
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="mb-4 flex items-center gap-3">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索执行ID或套件名..."
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            className="pl-9"
          />
        </div>
        <div className="flex items-center gap-1">
          {[
            { value: 'ALL', label: '全部' },
            { value: 'passed', label: '通过' },
            { value: 'failed', label: '失败' },
            { value: 'running', label: '执行中' },
            { value: 'cancelled', label: '已取消' },
          ].map((item) => (
            <button
              key={item.value}
              type="button"
              onClick={() => {
                setStatusFilter(item.value);
                setPage(1);
              }}
              className={`rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
                statusFilter === item.value
                  ? 'bg-blue-600 text-white'
                  : 'text-slate-500 hover:bg-slate-100'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        {canExecute && selectedIds.length > 0 && (
          <Button
            variant="outline"
            size="sm"
            className="ml-auto text-red-600 hover:bg-red-50 hover:text-red-700"
            onClick={handleBulkDelete}
            disabled={bulkDeleting}
          >
            <Trash2 className="mr-1.5 h-3.5 w-3.5" />
            批量删除（{selectedIds.length}）
          </Button>
        )}
      </div>

      {runApi.loading ? (
        <LoadingState />
      ) : runApi.error ? (
        <ErrorState message={runApi.error} onRetry={runApi.refresh} />
      ) : runs.length === 0 ? (
        <EmptyState message="暂无执行记录" hint="在用例或套件页面触发执行" />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full">
            <thead>
              <tr className="border-b border-slate-100">
                <th className="w-16 px-3 py-2.5">
                  <input
                    type="checkbox"
                    className="h-3.5 w-3.5 align-middle"
                    checked={runs.length > 0 && runs.every((run) => selectedIds.includes(run.id))}
                    onChange={(event) =>
                      setSelectedIds(event.target.checked ? runs.map((run) => run.id) : [])
                    }
                  />
                </th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">执行ID</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">名称</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">类型</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">环境</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">触发</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">状态</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">用例结果</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">耗时</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">开始时间</th>
                <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => {
                const status = runStatusMap[run.status];
                const inProgress = run.status === 'running' || run.status === 'pending';
                return (
                  <Fragment key={run.id}>
                    <tr className="border-b border-slate-50 transition-colors hover:bg-slate-50/50">
                      <td className="px-3 py-2.5">
                        <div className="flex items-center gap-1.5">
                          <input
                            type="checkbox"
                            className="h-3.5 w-3.5"
                            checked={selectedIds.includes(run.id)}
                            onChange={() => toggleSelect(run.id)}
                          />
                          <button
                            type="button"
                            onClick={() => setExpanded(expanded === run.id ? null : run.id)}
                            className="rounded p-0.5 text-slate-400 hover:text-slate-600"
                          >
                            {expanded === run.id ? (
                              <ChevronDown className="h-4 w-4" />
                            ) : (
                              <ChevronRight className="h-4 w-4" />
                            )}
                          </button>
                        </div>
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="font-mono text-xs font-medium text-blue-600">{run.code}</span>
                      </td>
                      <td className="px-4 py-2.5 text-sm text-slate-700">{run.name}</td>
                      <td className="px-4 py-2.5">
                        <div className="flex flex-wrap items-center gap-1">
                          {run.case_kinds.length === 0 ? (
                            <span className="text-xs text-slate-400">-</span>
                          ) : (
                            run.case_kinds.map((kind) => (
                              <span
                                key={kind}
                                className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                                  kind === 'ui'
                                    ? 'bg-emerald-50 text-emerald-600'
                                    : 'bg-blue-50 text-blue-600'
                                }`}
                              >
                                {kind === 'ui' ? 'UI' : '接口'}
                              </span>
                            ))
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-600">
                          {run.environment_name || '-'}
                        </span>
                      </td>
                      <td className="px-4 py-2.5">
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${triggerColors[run.trigger]}`}
                        >
                          {triggerLabels[run.trigger]}
                        </span>
                      </td>
                      <td className="px-4 py-2.5">
                        <StatusBadge variant={status.variant}>
                          {inProgress && <Loader2 className="mr-1 h-3 w-3 animate-spin" />}
                          {status.label}
                        </StatusBadge>
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-1.5 text-xs">
                          <span className="flex items-center gap-0.5 text-emerald-600">
                            <CheckCircle2 className="h-3 w-3" />
                            {run.passed}
                          </span>
                          <span className="flex items-center gap-0.5 text-red-600">
                            <XCircle className="h-3 w-3" />
                            {run.failed}
                          </span>
                          {run.error_count > 0 && (
                            <span className="text-amber-600">异常 {run.error_count}</span>
                          )}
                          {run.skipped > 0 && (
                            <span className="text-slate-400">跳过 {run.skipped}</span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-2.5 text-xs text-slate-500">
                        {formatDuration(run.duration_ms)}
                      </td>
                      <td className="px-4 py-2.5 text-xs text-slate-500">
                        {formatDateTime(run.created_at)}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center justify-end gap-1">
                          {canExecute && inProgress && (
                            <button
                              type="button"
                              onClick={() => handleCancel(run)}
                              title="取消"
                              className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                            >
                              <Ban className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {canExecute && run.status === 'failed' && (
                            <button
                              type="button"
                              onClick={() => handleRerun(run, 'failed')}
                              title="失败重跑"
                              className="rounded p-1 text-amber-500 hover:bg-amber-50"
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {canExecute && !inProgress && (
                            <button
                              type="button"
                              onClick={() => handleRerun(run, 'all')}
                              title="全量重跑"
                              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                            >
                              <RotateCcw className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {(run.status === 'passed' ||
                            run.status === 'failed' ||
                            run.status === 'error') && (
                            <button
                              type="button"
                              onClick={() => handleViewReport(run)}
                              title="在线查看 Allure 报告"
                              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                            >
                              <ExternalLink className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {(run.status === 'passed' ||
                            run.status === 'failed' ||
                            run.status === 'error') && (
                            <button
                              type="button"
                              onClick={() => handleDownload(run)}
                              title="下载 Allure 报告 ZIP"
                              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                            >
                              <Download className="h-3.5 w-3.5" />
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => handleExportCases(run)}
                            title="导出用例结果 CSV"
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                          >
                            <FileDown className="h-3.5 w-3.5" />
                          </button>
                          {(run.status === 'passed' ||
                            run.status === 'failed' ||
                            run.status === 'error') && (
                            <button
                              type="button"
                              onClick={() => handleJunit(run)}
                              title="导出 JUnit XML"
                              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-indigo-600"
                            >
                              <FileCode2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {(run.status === 'passed' ||
                            run.status === 'failed' ||
                            run.status === 'error') && (
                            <button
                              type="button"
                              onClick={() => setNotifyRun(run)}
                              title="发送执行结果邮件"
                              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                            >
                              <Mail className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {(run.status === 'passed' ||
                            run.status === 'failed' ||
                            run.status === 'error') && (
                            <button
                              type="button"
                              onClick={() => setCompareRun(run)}
                              title="与基线执行对比"
                              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                            >
                              <GitCompare className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {canExecute && !inProgress && (
                            <button
                              type="button"
                              onClick={() => handleDelete(run)}
                              title="删除执行记录"
                              className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                    {expanded === run.id && (
                      <tr className="bg-slate-50/60">
                        <td colSpan={11} className="px-6 py-4">
                          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs font-medium text-slate-700">用例执行结果</span>
                            <span className="text-[11px] text-slate-400">
                              触发人 {run.triggered_by_name || '-'} · 开始 {formatDateTime(run.started_at)} ·
                              结束 {formatDateTime(run.finished_at)}
                            </span>
                            {run.options?.queue ? (
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-500">
                                队列 {String(run.options.queue)}
                              </span>
                            ) : null}
                            {Array.isArray(run.options?.groups) && run.options.groups.length > 0 && (
                              <span className="text-[11px] text-slate-400">
                                {(run.options.groups as RunGroupStat[])
                                  .map(
                                    (group) =>
                                      `${group.name.toUpperCase()} ${group.cases} 例/${group.workers} 并发/${formatDuration(group.elapsed_ms)}`
                                  )
                                  .join(' · ')}
                              </span>
                            )}
                            {run.error_message && (
                              <span className="font-mono text-[11px] text-red-500">
                                {run.error_message.split('\n')[0]}
                              </span>
                            )}
                          </div>
                          <RunCases runId={run.id} />
                          <RunArtifacts runId={run.id} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
          <div className="px-4 pb-3">
            <DataPagination
              page={runApi.data?.page ?? page}
              pageSize={runApi.data?.page_size ?? pageSize}
              total={runApi.data?.count ?? 0}
              totalPages={runApi.data?.total_pages ?? 1}
              onPageChange={(next) => {
                setPage(next);
                setSelectedIds([]);
              }}
              onPageSizeChange={(size) => {
                setPageSize(size);
                setPage(1);
              }}
              className="mt-0 rounded-none border-0 border-t border-slate-100 px-1"
            />
          </div>
        </div>
      )}

      {notifyRun && <NotifyDialog run={notifyRun} onClose={() => setNotifyRun(null)} />}
      {compareRun && (
        <CompareDialog run={compareRun} onClose={() => setCompareRun(null)} />
      )}
    </div>
  );
}
