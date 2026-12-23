'use client';

import { useMemo, useState } from 'react';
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
import { useCapability } from '@/lib/capability';
import { apiRequest, type Paginated } from '@/lib/api';
import { formatDateTime, formatRelative, runStatusMap } from '@/lib/format';
import type { Environment, TestCase, TestSuite } from '@/lib/types';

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
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [caseIds, setCaseIds] = useState<number[]>([]);
  const [runSuite, setRunSuite] = useState<TestSuite | null>(null);
  const [runEnvId, setRunEnvId] = useState('');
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

  const suiteApi = useApi<Paginated<TestSuite>>(selectedId ? query : null);
  const envApi = useApi<Paginated<Environment>>(
    selectedId ? `/environments/?project=${selectedId}&page_size=100` : null
  );
  const caseApi = useApi<Paginated<TestCase>>(
    selectedId ? `/testcases/?project=${selectedId}&page_size=200` : null
  );
  const suites = suiteApi.data?.results ?? [];
  const environments = envApi.data?.results ?? [];
  const cases = caseApi.data?.results ?? [];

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
        { method: 'POST', body: { environment: Number(runEnvId) } }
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
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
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
                {cases.length > 0 && (
                  <button
                    type="button"
                    className="text-xs text-blue-600"
                    onClick={() =>
                      setCaseIds(
                        caseIds.length === cases.length ? [] : cases.map((item) => item.id)
                      )
                    }
                  >
                    {caseIds.length === cases.length ? '取消全选' : '全选'}
                  </button>
                )}
              </div>
              <div className="max-h-40 overflow-y-auto rounded-md border border-slate-200 p-2">
                {cases.length === 0 ? (
                  <p className="p-2 text-xs text-slate-400">暂无可用用例</p>
                ) : (
                  cases.map((item) => (
                    <label
                      key={item.id}
                      className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-xs hover:bg-slate-50"
                    >
                      <input
                        type="checkbox"
                        checked={caseIds.includes(item.id)}
                        onChange={() => toggleCase(item.id)}
                      />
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
