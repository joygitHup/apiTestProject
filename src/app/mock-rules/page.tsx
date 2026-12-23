'use client';

import { useEffect, useMemo, useState } from 'react';
import { Copy, FlaskConical, Pencil, Plus, Search, Trash2 } from 'lucide-react';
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
import { readUrlParams, writeUrlParams } from '@/hooks/use-url-filters';
import { API_BASE, apiRequest, type Paginated } from '@/lib/api';
import { useCapability } from '@/lib/capability';
import type { HttpMethod, MockRule } from '@/lib/types';

const methods: HttpMethod[] = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'];

const matchLabels: Record<string, string> = {
  exact: '精确匹配',
  prefix: '前缀匹配',
  regex: '正则匹配',
};

const methodColors: Record<string, string> = {
  GET: 'text-emerald-600',
  POST: 'text-blue-600',
  PUT: 'text-amber-600',
  DELETE: 'text-red-500',
  PATCH: 'text-purple-600',
};

interface MockForm {
  name: string;
  method: HttpMethod;
  path: string;
  match_type: 'exact' | 'prefix' | 'regex';
  status_code: number;
  delay_ms: number;
  priority: number;
  enabled: boolean;
  description: string;
  headers: string;
  body: string;
}

const emptyForm: MockForm = {
  name: '',
  method: 'GET',
  path: '/',
  match_type: 'exact',
  status_code: 200,
  delay_ms: 0,
  priority: 100,
  enabled: true,
  description: '',
  headers: '{}',
  body: '{}',
};

/** Mock 服务对外地址：去掉 /api/v1 前缀后拼 /api/mock。 */
const MOCK_BASE = `${API_BASE.replace(/\/api\/v1\/?$/, '')}/api/mock`;

export default function MockRulesPage() {
  const { selectedId, selected } = useProjects();
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<MockForm>(emptyForm);
  const confirm = useConfirm();
  const can = useCapability();
  const canWrite = can('api:write');

  const query = useMemo(() => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (selectedId) params.set('project', String(selectedId));
    if (search) params.set('search', search);
    return `/mock-rules/?${params.toString()}`;
  }, [selectedId, page, pageSize, search]);

  const ruleApi = useApi<Paginated<MockRule>>(selectedId ? query : null);
  const rules = ruleApi.data?.results ?? [];

  useEffect(() => {
    const params = readUrlParams(['search', 'page', 'page_size']);
    if (params.search) setSearch(params.search);
    if (params.page) setPage(Number(params.page));
    if (params.page_size) setPageSize(Number(params.page_size));
  }, []);

  useEffect(() => {
    writeUrlParams({ search, page: page > 1 ? page : '', page_size: pageSize });
  }, [search, page, pageSize]);

  const openCreate = () => {
    setEditingId(null);
    setForm(emptyForm);
    setOpen(true);
  };

  const openEdit = (rule: MockRule) => {
    setEditingId(rule.id);
    setForm({
      name: rule.name,
      method: rule.method,
      path: rule.path,
      match_type: rule.match_type,
      status_code: rule.status_code,
      delay_ms: rule.delay_ms,
      priority: rule.priority,
      enabled: rule.enabled,
      description: rule.description,
      headers: JSON.stringify(rule.headers ?? {}, null, 2),
      body: JSON.stringify(rule.body ?? {}, null, 2),
    });
    setOpen(true);
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedId) return;
    let headers: unknown;
    let body: unknown;
    try {
      headers = JSON.parse(form.headers || '{}');
      body = JSON.parse(form.body || '{}');
    } catch {
      toast.error('响应头或响应体不是合法的 JSON');
      return;
    }
    const payload = {
      project: selectedId,
      name: form.name,
      method: form.method,
      path: form.path,
      match_type: form.match_type,
      status_code: Number(form.status_code),
      delay_ms: Number(form.delay_ms),
      priority: Number(form.priority),
      enabled: form.enabled,
      description: form.description,
      headers,
      body,
    };
    setSaving(true);
    try {
      if (editingId) {
        await apiRequest(`/mock-rules/${editingId}/`, { method: 'PATCH', body: payload });
        toast.success('Mock 规则已更新');
      } else {
        await apiRequest('/mock-rules/', { method: 'POST', body: payload });
        toast.success('Mock 规则已创建');
      }
      setOpen(false);
      ruleApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const toggleEnabled = async (rule: MockRule) => {
    try {
      await apiRequest(`/mock-rules/${rule.id}/`, {
        method: 'PATCH',
        body: { enabled: !rule.enabled },
      });
      ruleApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '状态切换失败');
    }
  };

  const handleDelete = async (rule: MockRule) => {
    const confirmed = await confirm({
      title: '删除 Mock 规则',
      description: `确认删除规则「${rule.name}」？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/mock-rules/${rule.id}/`, { method: 'DELETE' });
      toast.success('Mock 规则已删除');
      ruleApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const copyUrl = async (rule: MockRule) => {
    const url = `${MOCK_BASE}${rule.path}${selected?.code ? `?_project=${selected.code}` : ''}`;
    try {
      await navigator.clipboard.writeText(url);
      toast.success('Mock 地址已复制');
    } catch {
      toast.error(`复制失败，请手动复制：${url}`);
    }
  };

  if (!selectedId) {
    return (
      <div>
        <PageHeader title="Mock 规则" description="为被测系统提供稳定的模拟响应" />
        <EmptyState message="请先创建并选择项目" />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="Mock 规则"
        description={`${selected?.name ?? ''} 的 Mock 规则，按优先级匹配并返回模拟响应`}
        actions={
          canWrite ? (
            <Button size="sm" onClick={openCreate}>
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              新建规则
            </Button>
          ) : (
            <span className="text-xs text-slate-400">只读角色不可维护 Mock 规则</span>
          )
        }
      />

      <div className="mb-4 flex items-center gap-3">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索规则名称或路径..."
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            className="pl-9"
          />
        </div>
        <span className="ml-auto font-mono text-[11px] text-slate-400">
          公共地址 {MOCK_BASE}
          {selected?.code ? `?_project=${selected.code}` : ''}
        </span>
      </div>

      {ruleApi.loading ? (
        <LoadingState />
      ) : ruleApi.error ? (
        <ErrorState message={ruleApi.error} onRetry={ruleApi.refresh} />
      ) : rules.length === 0 ? (
        <EmptyState message="暂无 Mock 规则" hint="新建规则后可按接口路径返回模拟响应" />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full">
            <thead>
              <tr className="border-b border-slate-100">
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">规则</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">匹配</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">响应</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">优先级</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">状态</th>
                <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
              </tr>
            </thead>
            <tbody>
              {rules.map((rule) => (
                <tr key={rule.id} className="border-b border-slate-50 hover:bg-slate-50/60">
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <FlaskConical className="h-4 w-4 text-slate-400" />
                      <div>
                        <div className="text-sm font-medium text-slate-700">{rule.name}</div>
                        <div className="text-[11px] text-slate-400">
                          {rule.description || '暂无说明'}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1.5">
                      <span className={`font-mono text-xs font-medium ${methodColors[rule.method]}`}>
                        {rule.method}
                      </span>
                      <span className="max-w-56 truncate font-mono text-xs text-slate-600">
                        {rule.path}
                      </span>
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-400">
                      {matchLabels[rule.match_type] ?? rule.match_type}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    <span className="font-mono">HTTP {rule.status_code}</span>
                    {rule.delay_ms > 0 && (
                      <span className="ml-2 text-amber-600">延迟 {rule.delay_ms}ms</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">{rule.priority}</td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      disabled={!canWrite}
                      onClick={() => toggleEnabled(rule)}
                      title={canWrite ? '点击切换启用状态' : '无权限修改'}
                      className="disabled:cursor-not-allowed"
                    >
                      <StatusBadge variant={rule.enabled ? 'success' : 'default'}>
                        {rule.enabled ? '启用' : '停用'}
                      </StatusBadge>
                    </button>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-0.5">
                      <button
                        type="button"
                        title="复制 Mock 地址"
                        onClick={() => copyUrl(rule)}
                        className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                      >
                        <Copy className="h-3.5 w-3.5" />
                      </button>
                      {canWrite && (
                        <>
                          <button
                            type="button"
                            title="编辑规则"
                            onClick={() => openEdit(rule)}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            title="删除规则"
                            onClick={() => handleDelete(rule)}
                            className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="px-4 pb-3">
            <DataPagination
              page={ruleApi.data?.page ?? page}
              pageSize={ruleApi.data?.page_size ?? pageSize}
              total={ruleApi.data?.count ?? 0}
              totalPages={ruleApi.data?.total_pages ?? 1}
              onPageChange={setPage}
              onPageSizeChange={(size) => {
                setPageSize(size);
                setPage(1);
              }}
              className="mt-0 rounded-none border-0 border-t border-slate-100 px-1"
            />
          </div>
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[85vh] max-w-2xl overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{editingId ? '编辑 Mock 规则' : '新建 Mock 规则'}</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleSubmit}>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-sm font-medium text-slate-700">规则名称</label>
                <Input
                  className="mt-1.5"
                  placeholder="如: 用户服务未就绪"
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                  required
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">说明</label>
                <Input
                  className="mt-1.5"
                  placeholder="规则用途"
                  value={form.description}
                  onChange={(event) => setForm({ ...form, description: event.target.value })}
                />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="text-sm font-medium text-slate-700">请求方法</label>
                <select
                  className="mt-1.5 h-9 w-full rounded-md border border-slate-200 px-3 text-sm"
                  value={form.method}
                  onChange={(event) =>
                    setForm({ ...form, method: event.target.value as HttpMethod })
                  }
                >
                  {methods.map((method) => (
                    <option key={method} value={method}>
                      {method}
                    </option>
                  ))}
                </select>
              </div>
              <div className="col-span-2">
                <label className="text-sm font-medium text-slate-700">匹配路径</label>
                <Input
                  className="mt-1.5 font-mono"
                  placeholder="/api/users"
                  value={form.path}
                  onChange={(event) => setForm({ ...form, path: event.target.value })}
                  required
                />
              </div>
            </div>
            <div className="grid grid-cols-4 gap-3">
              <div>
                <label className="text-sm font-medium text-slate-700">匹配方式</label>
                <select
                  className="mt-1.5 h-9 w-full rounded-md border border-slate-200 px-2 text-sm"
                  value={form.match_type}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      match_type: event.target.value as MockForm['match_type'],
                    })
                  }
                >
                  {Object.entries(matchLabels).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">状态码</label>
                <Input
                  className="mt-1.5"
                  type="number"
                  min={100}
                  max={599}
                  value={form.status_code}
                  onChange={(event) =>
                    setForm({ ...form, status_code: Number(event.target.value) })
                  }
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">延迟(ms)</label>
                <Input
                  className="mt-1.5"
                  type="number"
                  min={0}
                  value={form.delay_ms}
                  onChange={(event) =>
                    setForm({ ...form, delay_ms: Number(event.target.value) })
                  }
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">优先级</label>
                <Input
                  className="mt-1.5"
                  type="number"
                  min={0}
                  value={form.priority}
                  onChange={(event) =>
                    setForm({ ...form, priority: Number(event.target.value) })
                  }
                />
              </div>
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">响应头 JSON</label>
              <textarea
                className="mt-1.5 h-24 w-full rounded-md border border-slate-200 p-2.5 font-mono text-xs outline-none focus:border-blue-400"
                value={form.headers}
                onChange={(event) => setForm({ ...form, headers: event.target.value })}
              />
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">响应体 JSON</label>
              <textarea
                className="mt-1.5 h-32 w-full rounded-md border border-slate-200 p-2.5 font-mono text-xs outline-none focus:border-blue-400"
                value={form.body}
                onChange={(event) => setForm({ ...form, body: event.target.value })}
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-600">
              <input
                type="checkbox"
                className="h-3.5 w-3.5"
                checked={form.enabled}
                onChange={(event) => setForm({ ...form, enabled: event.target.checked })}
              />
              创建后立即启用
            </label>
            <div className="sticky bottom-0 flex justify-end gap-2 bg-white pt-2">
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
    </div>
  );
}
