'use client';

import { useEffect, useMemo, useState } from 'react';
import { Plus, Search, Play, Clock, Loader2, Pencil, Copy, Trash2, Power } from 'lucide-react';
import { toast } from 'sonner';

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
import { useDebouncedValue } from '@/hooks/use-debounced-value';
import { useCapability } from '@/lib/capability';
import { apiRequest, type Paginated } from '@/lib/api';
import { formatDateTime, formatRelative, runStatusMap } from '@/lib/format';
import type { BrowserName, Environment, TestCase, TestSuite, UiElement } from '@/lib/types';

const BROWSER_OPTIONS: Array<{ value: BrowserName; label: string }> = [
  { value: 'chromium', label: 'Chromium' },
  { value: 'firefox', label: 'Firefox' },
  { value: 'webkit', label: 'WebKit' },
];

const ALL_BROWSERS: BrowserName[] = ['chromium', 'firefox', 'webkit'];

/** 浏览器矩阵快捷预设：冒烟覆盖三内核，回归只跑 chromium 省资源 */
const BROWSER_PRESETS: Array<{
  key: string;
  label: string;
  hint: string;
  value: BrowserName[];
}> = [
  { key: 'smoke', label: '冒烟', hint: '三浏览器全跑，覆盖内核差异', value: ALL_BROWSERS },
  { key: 'regression', label: '回归', hint: '仅 chromium，执行最快', value: ['chromium'] },
];

const emptyForm = {
  name: '',
  description: '',
  environment: '',
  schedule_cron: '',
  enabled: true,
  is_parallel: true,
  max_parallel: 2,
  stop_on_failure: false,
  rerun_failures: 0,
};

export default function SuitesPage() {
  const { selectedId, selected } = useProjects();
  const can = useCapability();
  const canWrite = can('suite:write');
  const [searchInput, setSearchInput] = useState('');
  // 查询用防抖值，避免每次按键都重建请求
  const search = useDebouncedValue(searchInput.trim());
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [caseIds, setCaseIds] = useState<number[]>([]);
  const [caseKindFilter, setCaseKindFilter] = useState<'all' | 'api' | 'ui'>('all');
  const [runSuite, setRunSuite] = useState<TestSuite | null>(null);
  const [runEnvId, setRunEnvId] = useState('');
  const [runBrowsers, setRunBrowsers] = useState<BrowserName[]>(ALL_BROWSERS);
  // 会话过期时临时关闭登录态复用
  const [skipStorageState, setSkipStorageState] = useState(false);
  const [running, setRunning] = useState(false);
  const confirm = useConfirm();

  const query = useMemo(() => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (selectedId) params.set('project', String(selectedId));
    if (search) params.set('search', search);
    return `/suites/?${params.toString()}`;
  }, [selectedId, page, pageSize, search]);

  useEffect(() => {
    // 搜索条件变化后回到第一页
    setPage(1);
  }, [search]);

  const suiteApi = useApi<Paginated<TestSuite>>(selectedId ? query : null);
  const envApi = useApi<Paginated<Environment>>(
    selectedId ? `/environments/?project=${selectedId}&page_size=100` : null
  );
  const caseApi = useApi<Paginated<TestCase>>(
    selectedId ? `/testcases/?project=${selectedId}&page_size=200` : null
  );
  // 执行前预检：该项目有多少元素已被巡检判定为失效
  const brokenApi = useApi<Paginated<UiElement>>(
    runSuite && selectedId
      ? `/ui-elements/?project=${selectedId}&health_status=broken&page_size=1`
      : null
  );
  const brokenElementCount = brokenApi.data?.count ?? 0;
  const suiteHasUi = Boolean((runSuite?.case_kinds ?? []).includes('ui'));
  const suites = suiteApi.data?.results ?? [];
  const environments = envApi.data?.results ?? [];
  const cases = caseApi.data?.results ?? [];
  // 选择用例时按类型过滤：接口用例与 UI 用例分开查看
  const visibleCases =
    caseKindFilter === 'all' ? cases : cases.filter((item) => item.kind === caseKindFilter);
  const caseKindCounts = {
    api: cases.filter((item) => item.kind !== 'ui').length,
    ui: cases.filter((item) => item.kind === 'ui').length,
  };
  const allVisibleSelected =
    visibleCases.length > 0 && visibleCases.every((item) => caseIds.includes(item.id));

  const toggleCase = (caseId: number) => {
    setCaseIds((prev) =>
      prev.includes(caseId) ? prev.filter((id) => id !== caseId) : [...prev, caseId]
    );
  };

  const openCreate = () => {
    setEditingId(null);
    setForm({
      ...emptyForm,
      environment: environments[0] ? String(environments[0].id) : '',
    });
    setCaseIds([]);
    setCaseKindFilter('all');
    setOpen(true);
  };

  const openEdit = (suite: TestSuite) => {
    setEditingId(suite.id);
    setForm({
      name: suite.name,
      description: suite.description,
      environment: suite.environment ? String(suite.environment) : '',
      schedule_cron: suite.schedule_cron,
      enabled: suite.enabled,
      is_parallel: suite.is_parallel,
      max_parallel: suite.max_parallel,
      stop_on_failure: suite.stop_on_failure,
      rerun_failures: suite.rerun_failures,
    });
    setCaseIds(suite.case_items?.map((item) => item.case) ?? []);
    setCaseKindFilter('all');
    setOpen(true);
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedId) return;
    setSaving(true);
    try {
      const body = {
        name: form.name,
        description: form.description,
        environment: form.environment ? Number(form.environment) : null,
        schedule_cron: form.schedule_cron,
        enabled: form.enabled,
        is_parallel: form.is_parallel,
        max_parallel: Number(form.max_parallel),
        stop_on_failure: form.stop_on_failure,
        rerun_failures: Number(form.rerun_failures),
        case_ids: caseIds,
      };
      if (editingId) {
        await apiRequest(`/suites/${editingId}/`, { method: 'PATCH', body });
        toast.success('套件已更新');
        setOpen(false);
        suiteApi.refresh();
      } else {
        await apiRequest('/suites/', { method: 'POST', body: { ...body, project: selectedId } });
        toast.success('套件创建成功');
        setOpen(false);
        suiteApi.refresh();
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (suite: TestSuite) => {
    const confirmed = await confirm({
      title: '删除测试套件',
      description: `确认删除套件「${suite.name}」？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/suites/${suite.id}/`, { method: 'DELETE' });
      toast.success('套件已删除');
      suiteApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const handleDuplicate = async (suite: TestSuite) => {
    try {
      await apiRequest(`/suites/${suite.id}/duplicate/`, { method: 'POST' });
      toast.success('套件已复制');
      suiteApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '复制失败');
    }
  };

  const handleToggleEnabled = async (suite: TestSuite) => {
    try {
      await apiRequest(`/suites/${suite.id}/`, {
        method: 'PATCH',
        body: { enabled: !suite.enabled },
      });
      toast.success(suite.enabled ? '已暂停定时调度' : '已启用定时调度');
      suiteApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '更新失败');
    }
  };

  const handleRun = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!runSuite || !runEnvId) return;
    setRunning(true);
    try {
      const result = await apiRequest<{ run_no: string }>(
        `/suites/${runSuite.id}/run/`,
        {
          method: 'POST',
          body: {
            environment: Number(runEnvId),
            ...(runBrowsers.length ? { ui_browsers: runBrowsers } : {}),
            // 会话过期时可临时关闭登录态复用，避免整批 UI 用例集中在登录页失败
            ...(skipStorageState ? { ui_storage_state: '' } : {}),
          },
        }
      );
      toast.success(`已触发执行 ${result.run_no}`);
      setRunSuite(null);
      setRunEnvId('');
      suiteApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '执行失败');
    } finally {
      setRunning(false);
    }
  };

  if (!selectedId) {
    return (
      <div>
        <PageHeader title="测试套件" description="组装用例集合用于批量执行与回归测试" />
        <EmptyState message="请先创建并选择项目" />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="测试套件"
        description={`${selected?.name ?? ''} 的套件，支持批量执行与 Cron 定时调度`}
        actions={
          canWrite ? (
            <Button size="sm" onClick={openCreate}>
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              新建套件
            </Button>
          ) : (
            <span className="text-xs text-slate-400">只读角色不可编辑套件</span>
          )
        }
      />

      <div className="mb-4 flex items-center gap-3">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索套件..."
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            className="pl-9"
          />
        </div>
        <span className="ml-auto text-xs text-slate-400">共 {suiteApi.data?.count ?? 0} 个套件</span>
      </div>

      {suiteApi.loading ? (
        <LoadingState />
      ) : suiteApi.error ? (
        <ErrorState message={suiteApi.error} onRetry={suiteApi.refresh} />
      ) : suites.length === 0 ? (
        <EmptyState message="暂无测试套件" hint="点击右上角新建套件并选择用例" />
      ) : (
        <>
        <div className="grid grid-cols-2 gap-4">
          {suites.map((suite) => {
            const status = suite.last_status
              ? runStatusMap[suite.last_status as keyof typeof runStatusMap]
              : null;
            return (
              <div
                key={suite.id}
                className="rounded-lg border border-slate-200 bg-white p-5 transition-all hover:border-blue-200 hover:shadow-sm"
              >
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900">{suite.name}</h3>
                    <p className="mt-1 line-clamp-2 text-xs text-slate-500">
                      {suite.description || '暂无描述'}
                    </p>
                  </div>
                  {status ? (
                    <StatusBadge variant={status.variant}>{status.label}</StatusBadge>
                  ) : (
                    <StatusBadge variant="default">未执行</StatusBadge>
                  )}
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                  <span>{suite.case_count} 个用例</span>
                  {(suite.case_kinds ?? []).map((kind) => (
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
                  ))}
                  <span className="rounded bg-slate-100 px-1.5 py-0.5">
                    {suite.environment_name || '未指定环境'}
                  </span>
                  <span className="flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    {suite.schedule_cron || '未配置定时'}
                  </span>
                  {suite.enabled ? (
                    <StatusBadge variant="success">定时启用</StatusBadge>
                  ) : (
                    <StatusBadge variant="default">已暂停</StatusBadge>
                  )}
                </div>

                <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3">
                  <span className="text-[11px] text-slate-400">
                    最近执行 {formatRelative(suite.last_run_at)}
                    {suite.schedule_cron && (
                      <span className="ml-2">
                        下次 {suite.enabled ? formatDateTime(suite.next_run_at) : '已暂停'}
                      </span>
                    )}
                  </span>
                  <div className="flex items-center gap-0.5">
                    <button
                      type="button"
                      title="编辑套件"
                      onClick={() => openEdit(suite)}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      title="复制套件"
                      onClick={() => handleDuplicate(suite)}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                    >
                      <Copy className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      title={suite.enabled ? '暂停定时' : '启用定时'}
                      onClick={() => handleToggleEnabled(suite)}
                      className="rounded p-1 text-slate-400 hover:bg-amber-50 hover:text-amber-600"
                    >
                      <Power className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      title="删除套件"
                      onClick={() => handleDelete(suite)}
                      className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setRunSuite(suite);
                        setRunEnvId(
                          suite.environment
                            ? String(suite.environment)
                            : environments[0]
                              ? String(environments[0].id)
                              : ''
                        );
                      }}
                      className="ml-1 flex items-center gap-1 rounded px-2 py-1 text-xs font-medium text-blue-600 hover:bg-blue-50"
                    >
                      <Play className="h-3 w-3" />
                      执行
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
        <DataPagination
          page={suiteApi.data?.page ?? page}
          pageSize={suiteApi.data?.page_size ?? pageSize}
          total={suiteApi.data?.count ?? 0}
          totalPages={suiteApi.data?.total_pages ?? 1}
          onPageChange={setPage}
          onPageSizeChange={(size) => {
            setPageSize(size);
            setPage(1);
          }}
        />
        </>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{editingId ? '编辑测试套件' : '新建测试套件'}</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleSubmit}>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="text-sm font-medium text-slate-700">套件名称</label>
                <Input
                  placeholder="如: 冒烟测试套件"
                  className="mt-1.5"
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                  required
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">描述</label>
                <Input
                  placeholder="套件描述"
                  className="mt-1.5"
                  value={form.description}
                  onChange={(event) => setForm({ ...form, description: event.target.value })}
                />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="text-sm font-medium text-slate-700">执行环境</label>
                <select
                  className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                  value={form.environment}
                  onChange={(event) => setForm({ ...form, environment: event.target.value })}
                >
                  <option value="">不指定</option>
                  {environments.map((environment) => (
                    <option key={environment.id} value={environment.id}>
                      {environment.name} - {environment.label || environment.base_url}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">定时策略（Cron）</label>
                <Input
                  placeholder="如: 0 8 * * *，留空为不定时"
                  className="mt-1.5 font-mono text-xs"
                  value={form.schedule_cron}
                  onChange={(event) => setForm({ ...form, schedule_cron: event.target.value })}
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(event) => setForm({ ...form, enabled: event.target.checked })}
              />
              启用定时调度
            </label>
            <div>
              <label className="text-sm font-medium text-slate-700">执行策略</label>
              <div className="mt-1.5 grid grid-cols-3 gap-2">
                <label className="flex items-center gap-2 rounded border border-slate-200 p-2.5 text-xs">
                  <input
                    type="checkbox"
                    checked={form.is_parallel}
                    onChange={(event) => setForm({ ...form, is_parallel: event.target.checked })}
                  />
                  并行执行
                </label>
                <label className="flex items-center gap-2 rounded border border-slate-200 p-2.5 text-xs">
                  <input
                    type="checkbox"
                    checked={form.stop_on_failure}
                    onChange={(event) =>
                      setForm({ ...form, stop_on_failure: event.target.checked })
                    }
                  />
                  失败即停
                </label>
                <label className="flex items-center gap-2 rounded border border-slate-200 p-2.5 text-xs">
                  失败重跑
                  <Input
                    type="number"
                    min={0}
                    className="h-7 w-16 text-xs"
                    value={form.rerun_failures}
                    onChange={(event) =>
                      setForm({ ...form, rerun_failures: Number(event.target.value) })
                    }
                  />
                  次
                </label>
              </div>
            </div>
            <div>
              <div className="mb-2 flex items-center justify-between">
                <label className="text-sm font-medium text-slate-700">
                  包含用例（已选 {caseIds.length}）
                </label>
                {visibleCases.length > 0 && (
                  <button
                    type="button"
                    className="text-xs text-blue-600"
                    onClick={() =>
                      setCaseIds((prev) =>
                        allVisibleSelected
                          ? prev.filter(
                              (id) => !visibleCases.some((item) => item.id === id)
                            )
                          : Array.from(
                              new Set([...prev, ...visibleCases.map((item) => item.id)])
                            )
                      )
                    }
                  >
                    {allVisibleSelected ? '取消全选' : '全选当前类型'}
                  </button>
                )}
              </div>
              <div className="mb-2 flex w-fit items-center gap-1 rounded-md border border-slate-200 bg-slate-50 p-0.5">
                {[
                  { value: 'all' as const, label: `全部 ${cases.length}` },
                  { value: 'api' as const, label: `接口 ${caseKindCounts.api}` },
                  { value: 'ui' as const, label: `UI ${caseKindCounts.ui}` },
                ].map((tab) => (
                  <button
                    key={tab.value}
                    type="button"
                    onClick={() => setCaseKindFilter(tab.value)}
                    className={`rounded px-2 py-0.5 text-[11px] transition-colors ${
                      caseKindFilter === tab.value
                        ? 'bg-white font-medium text-blue-600 shadow-sm'
                        : 'text-slate-500 hover:text-slate-700'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
              <div className="max-h-40 overflow-y-auto rounded-md border border-slate-200 p-2">
                {visibleCases.length === 0 ? (
                  <p className="p-2 text-xs text-slate-400">
                    {cases.length === 0 ? '暂无可用用例' : '当前类型下暂无用例'}
                  </p>
                ) : (
                  visibleCases.map((item) => (
                    <label
                      key={item.id}
                      className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-xs hover:bg-slate-50"
                    >
                      <input
                        type="checkbox"
                        checked={caseIds.includes(item.id)}
                        onChange={() => toggleCase(item.id)}
                      />
                      <span
                        className={`rounded px-1 py-0.5 text-[10px] font-medium ${
                          item.kind === 'ui'
                            ? 'bg-emerald-50 text-emerald-600'
                            : 'bg-blue-50 text-blue-600'
                        }`}
                      >
                        {item.kind === 'ui' ? 'UI' : '接口'}
                      </span>
                      <span className="text-slate-700">{item.name}</span>
                      <span className="ml-auto text-slate-400">{item.module}</span>
                    </label>
                  ))
                )}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setOpen(false)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={saving}>
                {saving ? '保存中...' : '保存'}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(runSuite)} onOpenChange={(value) => !value && setRunSuite(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>执行测试套件</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleRun}>
            <p className="text-sm text-slate-600">
              {runSuite?.name} · {runSuite?.case_count} 个用例
            </p>
            <div>
              <label className="text-sm font-medium text-slate-700">执行环境</label>
              <select
                className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                value={runEnvId}
                onChange={(event) => setRunEnvId(event.target.value)}
                required
              >
                {environments.length === 0 && <option value="">请先创建环境</option>}
                {environments.map((environment) => (
                  <option key={environment.id} value={environment.id}>
                    {environment.name} - {environment.label || environment.base_url}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">浏览器矩阵（仅 UI 用例生效）</label>
              <p className="mt-0.5 text-[11px] text-slate-500">
                临时裁剪本次执行的浏览器，减少浏览器资源占用；用例配置的矩阵会与这里取交集
              </p>
              <div className="mt-2 flex items-center gap-2">
                <span className="text-[11px] text-slate-400">快捷预设</span>
                {BROWSER_PRESETS.map((preset) => {
                  const active =
                    runBrowsers.length === preset.value.length &&
                    preset.value.every((name) => runBrowsers.includes(name));
                  return (
                    <button
                      key={preset.key}
                      type="button"
                      onClick={() => setRunBrowsers([...preset.value])}
                      title={preset.hint}
                      className={`rounded border px-2 py-0.5 text-[11px] transition-colors ${
                        active
                          ? 'border-blue-200 bg-blue-50 text-blue-600'
                          : 'border-slate-200 text-slate-500 hover:border-slate-300'
                      }`}
                    >
                      {preset.label}
                    </button>
                  );
                })}
                <span className="text-[11px] text-slate-400">
                  冒烟跑三浏览器，回归只跑 chromium
                </span>
              </div>
              <div className="mt-2 flex gap-5">
                {BROWSER_OPTIONS.map((option) => (
                  <label
                    key={option.value}
                    className="flex items-center gap-1.5 text-xs text-slate-600"
                  >
                    <input
                      type="checkbox"
                      checked={runBrowsers.includes(option.value)}
                      onChange={(event) =>
                        setRunBrowsers((prev) =>
                          event.target.checked
                            ? [...prev, option.value]
                            : prev.filter((item) => item !== option.value)
                        )
                      }
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50/60 px-3 py-2">
              <label className="flex items-center gap-2 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={skipStorageState}
                  onChange={(event) => setSkipStorageState(event.target.checked)}
                />
                本次不复用登录态（会话过期时勾选，避免整批 UI 用例卡在登录页）
              </label>
              {brokenElementCount > 0 && (
                <p className="mt-1.5 text-[11px] text-amber-600">
                  该项目有 {brokenElementCount} 个元素已被巡检标记为失效，UI 用例可能因定位失败中断，
                  建议先在元素库按「仅看已失效」处理
                </p>
              )}
              {suiteHasUi && (
                <p className="mt-1.5 text-[11px] text-slate-400">
                  含 UI 用例时浏览器段并发上限为 2；纯 UI 套件会进 ui 专用队列
                </p>
              )}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setRunSuite(null)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={running || !runEnvId}>
                {running && <Loader2 className="mr-1 h-3 w-3 animate-spin" />}
                开始执行
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
