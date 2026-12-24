'use client';

import { useMemo, useState, useEffect } from 'react';
import { Plus, Search, Upload, Code2, Pencil, Trash2, Play, FolderTree } from 'lucide-react';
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
import { readUrlParams, writeUrlParams } from '@/hooks/use-url-filters';
import { apiRequest, type Paginated } from '@/lib/api';
import { formatDate } from '@/lib/format';
import type { ApiDefinition, Environment, HttpMethod } from '@/lib/types';
import { cn } from '@/lib/utils';

const methods: HttpMethod[] = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'];
const filterMethods = ['ALL', 'GET', 'POST', 'PUT', 'PATCH', 'DELETE'];

const methodTextColors: Record<string, string> = {
  GET: 'text-emerald-600',
  POST: 'text-blue-600',
  PUT: 'text-amber-600',
  DELETE: 'text-red-500',
  PATCH: 'text-purple-600',
};

type GroupBy = 'auto' | 'tag' | 'path' | 'none';

const groupByOptions: Array<{ value: GroupBy; label: string; hint: string }> = [
  { value: 'auto', label: '智能归类', hint: 'Swagger 标签优先，标签缺失时按路径首段推断' },
  { value: 'tag', label: '按 Swagger 标签', hint: '取接口第一个有意义的 tag 作为模块名' },
  { value: 'path', label: '按路径首段', hint: '如 /api/v1/users/{id} → users' },
  { value: 'none', label: '不归类', hint: '全部归入「默认分组」，之后手工调整' },
];

const emptyForm = {
  name: '',
  method: 'GET' as HttpMethod,
  path: '',
  group: '默认分组',
  tags: '',
  description: '',
};

interface DebugResult {
  ok: boolean;
  status_code?: number;
  elapsed_ms: number;
  size?: number;
  url?: string;
  headers?: Record<string, string>;
  body?: string;
  json?: unknown;
  error?: string;
  request?: {
    method: string;
    url: string;
    headers: Record<string, string>;
    params: Record<string, unknown>;
    body: unknown;
  };
}

export default function ApisPage() {
  const { selectedId, selected } = useProjects();
  const can = useCapability();
  const canWrite = can('api:write');
  const [search, setSearch] = useState('');
  const [methodFilter, setMethodFilter] = useState('ALL');
  const [group, setGroup] = useState('全部');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [open, setOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [detail, setDetail] = useState<ApiDefinition | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [importMode, setImportMode] = useState<'url' | 'json'>('url');
  const [groupBy, setGroupBy] = useState<GroupBy>('auto');
  const [reclassifying, setReclassifying] = useState(false);
  const [swaggerUrl, setSwaggerUrl] = useState('http://127.0.0.1:8000/api/docs/');
  const [swaggerText, setSwaggerText] = useState('');
  const [debugTarget, setDebugTarget] = useState<ApiDefinition | null>(null);
  const [debugEnv, setDebugEnv] = useState('');
  const [debugMethod, setDebugMethod] = useState<HttpMethod>('GET');
  const [debugPath, setDebugPath] = useState('');
  const [debugHeaders, setDebugHeaders] = useState('{}');
  const [debugParams, setDebugParams] = useState('{}');
  const [debugBody, setDebugBody] = useState('');
  const [debugLoading, setDebugLoading] = useState(false);
  const [debugResult, setDebugResult] = useState<DebugResult | null>(null);
  const confirm = useConfirm();

  const environmentApi = useApi<Paginated<Environment>>(
    selectedId ? `/environments/?project=${selectedId}&page_size=100` : null
  );
  const environments = useMemo(
    () => environmentApi.data?.results ?? [],
    [environmentApi.data]
  );
  const effectiveEnv =
    debugEnv || (environments[0] ? String(environments[0].id) : '');

  const groupApi = useApi<Array<{ name: string; count: number }>>(
    selectedId ? `/apis/groups/?project=${selectedId}` : null
  );
  const groupStats = useMemo(() => groupApi.data ?? [], [groupApi.data]);
  const activeGroup = groupStats.some((item) => item.name === group) ? group : '全部';

  // 筛选与分页写入 URL，刷新或分享链接后可恢复
  useEffect(() => {
    const params = readUrlParams(['search', 'method', 'group', 'page', 'page_size']);
    if (params.search) setSearch(params.search);
    if (params.method) setMethodFilter(params.method);
    if (params.group) setGroup(params.group);
    if (params.page) setPage(Number(params.page));
    if (params.page_size) setPageSize(Number(params.page_size));
  }, []);

  useEffect(() => {
    writeUrlParams({
      search,
      method: methodFilter === 'ALL' ? '' : methodFilter,
      group: group === '全部' ? '' : group,
      page: page > 1 ? page : '',
      page_size: pageSize,
    });
  }, [search, methodFilter, group, page, pageSize]);

  const query = useMemo(() => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (selectedId) params.set('project', String(selectedId));
    if (search) params.set('search', search);
    if (methodFilter !== 'ALL') params.set('method', methodFilter);
    if (activeGroup !== '全部') params.set('group', activeGroup);
    return `/apis/?${params.toString()}`;
  }, [selectedId, page, pageSize, search, methodFilter, activeGroup]);

  const api = useApi<Paginated<ApiDefinition>>(selectedId ? query : null);
  const apis = useMemo(() => api.data?.results ?? [], [api.data]);

  const groupCounts = useMemo(() => {
    const total = groupStats.reduce((sum, item) => sum + item.count, 0);
    return [{ name: '全部', count: total }, ...groupStats];
  }, [groupStats]);

  const openCreate = () => {
    setEditingId(null);
    setForm(emptyForm);
    setOpen(true);
  };

  const openEdit = (item: ApiDefinition) => {
    setEditingId(item.id);
    setForm({
      name: item.name,
      method: item.method,
      path: item.path,
      group: item.group,
      tags: item.tags.join(', '),
      description: item.description,
    });
    setOpen(true);
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedId) return;
    setSaving(true);
    try {
      const body = {
        name: form.name,
        method: form.method,
        path: form.path,
        group: form.group,
        description: form.description,
        tags: form.tags
          .split(',')
          .map((tag) => tag.trim())
          .filter(Boolean),
      };
      if (editingId) {
        await apiRequest(`/apis/${editingId}/`, { method: 'PATCH', body });
        toast.success('接口已更新');
      } else {
        await apiRequest('/apis/', {
          method: 'POST',
          body: { ...body, project: selectedId },
        });
        toast.success('接口创建成功');
      }
      setOpen(false);
      setForm(emptyForm);
      api.refresh();
      groupApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (item: ApiDefinition) => {
    const confirmed = await confirm({
      title: '删除接口',
      description: `确认删除接口「${item.method} ${item.path}」？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/apis/${item.id}/`, { method: 'DELETE' });
      toast.success('接口已删除');
      setDetail(null);
      api.refresh();
      groupApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const handleImport = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedId) return;
    setSaving(true);
    try {
      let body: { project: number; spec?: unknown; url?: string; group_by: GroupBy };
      if (importMode === 'url') {
        if (!swaggerUrl.trim()) throw new Error('请输入在线文档地址');
        body = { project: selectedId, url: swaggerUrl.trim(), group_by: groupBy };
      } else {
        body = { project: selectedId, spec: JSON.parse(swaggerText), group_by: groupBy };
      }
      const result = await apiRequest<{ created: number; updated: number }>(
        '/apis/import-swagger/',
        { method: 'POST', body }
      );
      toast.success(`导入完成：新增 ${result.created} 个，更新 ${result.updated} 个`);
      setImportOpen(false);
      setSwaggerText('');
      api.refresh();
      groupApi.refresh();
    } catch (err) {
      toast.error(
        err instanceof SyntaxError
          ? 'Swagger JSON 格式不正确'
          : err instanceof Error
            ? err.message
            : '导入失败'
      );
    } finally {
      setSaving(false);
    }
  };

  const handleReclassify = async () => {
    if (!selectedId) return;
    const confirmed = await confirm({
      title: '重新归类接口模块',
      description:
        '将按 Swagger 标签（标签缺失时按路径首段）重新计算当前项目全部接口的模块名称，手工调整过的模块也会被覆盖。',
      confirmText: '开始归类',
    });
    if (!confirmed) return;
    setReclassifying(true);
    try {
      const result = await apiRequest<{ updated: number }>('/apis/reclassify/', {
        method: 'POST',
        body: { project: selectedId, group_by: groupBy },
      });
      toast.success(
        result.updated > 0 ? `已重新归类 ${result.updated} 个接口` : '模块名称已是最新，无需调整'
      );
      api.refresh();
      groupApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '重新归类失败');
    } finally {
      setReclassifying(false);
    }
  };

  const openDebug = (item: ApiDefinition) => {
    setDebugTarget(item);
    setDebugMethod(item.method);
    setDebugPath(item.path);
    setDebugHeaders(JSON.stringify(item.headers ?? {}, null, 2));
    setDebugParams(JSON.stringify(item.query_params ?? {}, null, 2));
    setDebugBody(
      item.body_template && Object.keys(item.body_template).length > 0
        ? JSON.stringify(item.body_template, null, 2)
        : ''
    );
    setDebugEnv('');
    setDebugResult(null);
  };

  const handleDebug = async () => {
    if (!debugTarget) return;
    setDebugLoading(true);
    setDebugResult(null);
    try {
      const headers = debugHeaders.trim() ? JSON.parse(debugHeaders) : {};
      const params = debugParams.trim() ? JSON.parse(debugParams) : {};
      const body = debugBody.trim() ? JSON.parse(debugBody) : undefined;
      const result = await apiRequest<DebugResult>(`/apis/${debugTarget.id}/debug/`, {
        method: 'POST',
        body: {
          environment: effectiveEnv ? Number(effectiveEnv) : undefined,
          method: debugMethod,
          path: debugPath,
          headers,
          params,
          body,
        },
      });
      setDebugResult(result);
    } catch (err) {
      toast.error(
        err instanceof SyntaxError
          ? '请求参数/请求体不是合法 JSON'
          : err instanceof Error
            ? err.message
            : '调试请求失败'
      );
    } finally {
      setDebugLoading(false);
    }
  };

  if (!selectedId) {
    return (
      <div>
        <PageHeader title="接口管理" description="管理接口定义，支持 Swagger 导入与请求封装配置" />
        <EmptyState message="请先创建并选择项目" />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="接口管理"
        description={`${selected?.name ?? ''} 的接口定义，支持 Swagger 导入与请求封装配置`}
        actions={
          canWrite ? (
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" onClick={() => setImportOpen(true)}>
                <Upload className="mr-1.5 h-3.5 w-3.5" />
                导入 Swagger
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={handleReclassify}
                disabled={reclassifying}
                title="按标签/路径重新计算接口模块名称"
              >
                <FolderTree className="mr-1.5 h-3.5 w-3.5" />
                {reclassifying ? '归类中...' : '重新归类模块'}
              </Button>
              <Button size="sm" onClick={openCreate}>
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                新建接口
              </Button>
            </div>
          ) : (
            <span className="text-xs text-slate-400">只读角色不可维护接口</span>
          )
        }
      />

      <div className="mb-4 flex items-center gap-3">
        <div className="relative w-80">
          <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索接口名称或路径..."
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            className="h-9 pl-9 text-xs"
          />
        </div>
        <div className="flex items-center gap-1">
          {filterMethods.map((method) => (
            <button
              key={method}
              type="button"
              onClick={() => {
                setMethodFilter(method);
                setPage(1);
              }}
              className={cn(
                'rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors',
                methodFilter === method
                  ? 'bg-blue-600 text-white'
                  : 'text-slate-500 hover:bg-slate-100'
              )}
            >
              {method === 'ALL' ? '全部' : method}
            </button>
          ))}
        </div>
        <span className="ml-auto text-xs text-slate-400">共 {api.data?.count ?? 0} 个接口</span>
      </div>

      {api.loading ? (
        <LoadingState />
      ) : api.error ? (
        <ErrorState message={api.error} onRetry={api.refresh} />
      ) : (
        <div className="flex flex-col items-stretch gap-4 lg:flex-row lg:items-start">
          <div className="flex shrink-0 gap-1 overflow-x-auto rounded-lg border border-slate-200 bg-white p-2 lg:w-44 lg:flex-col lg:overflow-visible">
            {groupCounts.map((item) => (
              <button
                key={item.name}
                type="button"
                onClick={() => {
                  setGroup(item.name);
                  setPage(1);
                }}
                className={cn(
                  'flex shrink-0 items-center justify-between gap-2 rounded-md px-2.5 py-2 text-xs transition-colors lg:w-full',
                  activeGroup === item.name
                    ? 'bg-blue-50 font-medium text-blue-600'
                    : 'text-slate-500 hover:bg-slate-50'
                )}
              >
                <span>{item.name}</span>
                <span
                  className={cn(
                    'text-[11px]',
                    activeGroup === item.name ? 'text-blue-400' : 'text-slate-400'
                  )}
                >
                  {item.count}
                </span>
              </button>
            ))}
          </div>

          <div className="min-w-0 flex-1 overflow-x-auto rounded-lg border border-slate-200 bg-white">
            {apis.length === 0 ? (
              <EmptyState message="暂无接口" hint="可以手工新建或导入 Swagger 文档" />
            ) : (
              <table className="w-full">
                <thead>
                  <tr className="border-b border-slate-100">
                    <th className="w-20 px-4 py-2.5 text-left text-xs font-medium text-slate-500">方法</th>
                    <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">接口名称</th>
                    <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">路径</th>
                    <th className="w-32 px-4 py-2.5 text-left text-xs font-medium text-slate-500">模块</th>
                    <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">标签</th>
                    <th className="w-24 px-4 py-2.5 text-left text-xs font-medium text-slate-500">状态</th>
                    <th className="w-32 px-4 py-2.5 text-left text-xs font-medium text-slate-500">更新时间</th>
                    <th className="w-20 px-4 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {apis.map((item) => (
                    <tr
                      key={item.id}
                      className="border-b border-slate-50 transition-colors hover:bg-slate-50/60"
                    >
                      <td className="px-4 py-2.5">
                        <span
                          className={cn(
                            'font-mono text-xs font-bold',
                            methodTextColors[item.method] ?? 'text-slate-600'
                          )}
                        >
                          {item.method}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-[13px] text-slate-700">{item.name}</td>
                      <td className="px-4 py-2.5">
                        <code className="font-mono text-[11px] text-slate-500">{item.path}</code>
                      </td>
                      <td className="px-4 py-2.5">
                        <button
                          type="button"
                          title="按该模块筛选"
                          onClick={() => {
                            setGroup(item.group || '默认分组');
                            setPage(1);
                          }}
                          className="inline-flex max-w-full items-center gap-1 truncate rounded border border-blue-100 bg-blue-50 px-1.5 py-0.5 text-[11px] text-blue-700 transition-colors hover:border-blue-300"
                        >
                          <FolderTree className="h-3 w-3 shrink-0" />
                          <span className="truncate">{item.group || '默认分组'}</span>
                        </button>
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex flex-wrap gap-1">
                          {item.tags.length === 0 ? (
                            <span className="text-[11px] text-slate-300">-</span>
                          ) : (
                            item.tags.map((tag) => (
                              <span
                                key={tag}
                                className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] text-slate-500"
                              >
                                {tag}
                              </span>
                            ))
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-2.5">
                        {item.status === 'active' ? (
                          <StatusBadge variant="success">正常</StatusBadge>
                        ) : (
                          <StatusBadge variant="warning">已废弃</StatusBadge>
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-xs text-slate-500">
                        {formatDate(item.updated_at)}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center justify-end gap-1">
                          <button
                            type="button"
                            title="在线调试"
                            onClick={() => openDebug(item)}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-emerald-600"
                          >
                            <Play className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            title="接口详情"
                            onClick={() => setDetail(item)}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                          >
                            <Code2 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            title="编辑接口"
                            onClick={() => openEdit(item)}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <div className="px-3 pb-3">
              <DataPagination
                page={api.data?.page ?? page}
                pageSize={api.data?.page_size ?? pageSize}
                total={api.data?.count ?? 0}
                totalPages={api.data?.total_pages ?? 1}
                onPageChange={setPage}
                onPageSizeChange={(size) => {
                  setPageSize(size);
                  setPage(1);
                }}
                className="mt-0 rounded-none border-0 border-t border-slate-100 px-1"
              />
            </div>
          </div>
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{editingId ? '编辑接口定义' : '新建接口定义'}</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleSubmit}>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="col-span-2">
                <label className="text-sm font-medium text-slate-700">接口名称</label>
                <Input
                  placeholder="如: 用户登录"
                  className="mt-1.5"
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                  required
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">请求方法</label>
                <select
                  className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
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
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">请求路径</label>
              <Input
                placeholder="/api/v1/..."
                className="mt-1.5 font-mono"
                value={form.path}
                onChange={(event) => setForm({ ...form, path: event.target.value })}
                required
              />
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="text-sm font-medium text-slate-700">模块名称</label>
                <Input
                  placeholder="如: 用户模块"
                  className="mt-1.5"
                  value={form.group}
                  onChange={(event) => setForm({ ...form, group: event.target.value })}
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">标签（逗号分隔）</label>
                <Input
                  placeholder="核心, 鉴权"
                  className="mt-1.5"
                  value={form.tags}
                  onChange={(event) => setForm({ ...form, tags: event.target.value })}
                />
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

      <Dialog open={importOpen} onOpenChange={setImportOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>导入 Swagger / OpenAPI</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleImport}>
            <div className="flex items-center gap-1 rounded-md bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => setImportMode('url')}
                className={cn(
                  'flex-1 rounded px-3 py-1.5 text-xs font-medium transition-colors',
                  importMode === 'url'
                    ? 'bg-white text-blue-600 shadow-sm'
                    : 'text-slate-500'
                )}
              >
                在线地址
              </button>
              <button
                type="button"
                onClick={() => setImportMode('json')}
                className={cn(
                  'flex-1 rounded px-3 py-1.5 text-xs font-medium transition-colors',
                  importMode === 'json'
                    ? 'bg-white text-blue-600 shadow-sm'
                    : 'text-slate-500'
                )}
              >
                粘贴 JSON
              </button>
            </div>

            {importMode === 'url' ? (
              <div>
                <label className="text-sm font-medium text-slate-700">Swagger / OpenAPI 地址</label>
                <Input
                  className="mt-1.5 font-mono text-xs"
                  placeholder="http://127.0.0.1:8000/api/docs/#/"
                  value={swaggerUrl}
                  onChange={(event) => setSwaggerUrl(event.target.value)}
                  required
                />
                <p className="mt-1.5 text-[11px] text-slate-400">
                  支持 Swagger UI 页面地址（自动解析其 schema 地址），也支持 OpenAPI JSON / YAML 地址。
                </p>
              </div>
            ) : (
              <div>
                <label className="text-sm font-medium text-slate-700">
                  粘贴 Swagger JSON（需包含 paths）
                </label>
                <textarea
                  className="mt-1.5 h-64 w-full rounded-md border border-slate-200 p-3 font-mono text-xs outline-none focus:border-blue-400"
                  placeholder='{"paths": {"/api/v1/users": {"get": {"summary": "用户列表"}}}}'
                  value={swaggerText}
                  onChange={(event) => setSwaggerText(event.target.value)}
                  required
                />
              </div>
            )}
            <div>
              <label className="text-sm font-medium text-slate-700">模块归类方式</label>
              <div className="mt-1.5 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                {groupByOptions.map((option) => (
                  <button
                    key={option.value}
                    type="button"
                    onClick={() => setGroupBy(option.value)}
                    className={cn(
                      'rounded-md border px-2.5 py-2 text-left transition-colors',
                      groupBy === option.value
                        ? 'border-blue-300 bg-blue-50'
                        : 'border-slate-200 hover:border-slate-300'
                    )}
                  >
                    <span
                      className={cn(
                        'block text-xs font-medium',
                        groupBy === option.value ? 'text-blue-700' : 'text-slate-700'
                      )}
                    >
                      {option.label}
                    </span>
                    <span className="block text-[11px] leading-4 text-slate-400">
                      {option.hint}
                    </span>
                  </button>
                ))}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setImportOpen(false)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={saving}>
                {saving ? '导入中...' : '开始导入'}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(detail)} onOpenChange={(value) => !value && setDetail(null)}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>接口详情</DialogTitle>
          </DialogHeader>
          {detail && (
            <div className="space-y-3 pt-2 text-sm">
              <div className="flex items-center gap-2">
                <span
                  className={cn(
                    'font-mono text-xs font-bold',
                    methodTextColors[detail.method] ?? 'text-slate-600'
                  )}
                >
                  {detail.method}
                </span>
                <code className="font-mono text-xs text-slate-700">{detail.path}</code>
                <span className="ml-auto text-xs text-slate-400">
                  {detail.source === 'swagger' ? 'Swagger 导入' : '手工创建'}
                </span>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <p className="text-xs text-slate-400">接口名称</p>
                  <p className="text-slate-700">{detail.name}</p>
                </div>
                <div>
                  <p className="text-xs text-slate-400">模块名称</p>
                  <p className="text-slate-700">{detail.group || '-'}</p>
                </div>
              </div>
              <div>
                <p className="text-xs text-slate-400">描述</p>
                <p className="text-slate-700">{detail.description || '暂无描述'}</p>
              </div>
              <div>
                <p className="mb-1 text-xs text-slate-400">请求头</p>
                <pre className="max-h-32 overflow-auto rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-600">
                  {JSON.stringify(detail.headers ?? {}, null, 2)}
                </pre>
              </div>
              <div>
                <p className="mb-1 text-xs text-slate-400">Query 参数</p>
                <pre className="max-h-32 overflow-auto rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-600">
                  {JSON.stringify(detail.query_params ?? {}, null, 2)}
                </pre>
              </div>
              <div>
                <p className="mb-1 text-xs text-slate-400">请求体模板</p>
                <pre className="max-h-40 overflow-auto rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-600">
                  {JSON.stringify(detail.body_template ?? {}, null, 2)}
                </pre>
              </div>
              <div className="flex items-center justify-between border-t border-slate-100 pt-3">
                <Button
                  variant="outline"
                  size="sm"
                  className="text-red-600 hover:bg-red-50 hover:text-red-700"
                  onClick={() => handleDelete(detail)}
                >
                  <Trash2 className="mr-1.5 h-3.5 w-3.5" />
                  删除接口
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    openDebug(detail);
                    setDetail(null);
                  }}
                >
                  <Play className="mr-1.5 h-3.5 w-3.5" />
                  在线调试
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    openEdit(detail);
                    setDetail(null);
                  }}
                >
                  <Pencil className="mr-1.5 h-3.5 w-3.5" />
                  编辑
                </Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>

      <Dialog
        open={Boolean(debugTarget)}
        onOpenChange={(value) => {
          if (!value) {
            setDebugTarget(null);
            setDebugResult(null);
          }
        }}
      >
        <DialogContent className="max-w-5xl">
          <DialogHeader>
            <DialogTitle>在线调试</DialogTitle>
          </DialogHeader>
          {debugTarget && (
            <div className="grid grid-cols-1 gap-4 pt-2 lg:grid-cols-2">
              <div className="space-y-3">
                <div>
                  <label className="text-xs font-medium text-slate-600">执行环境</label>
                  <select
                    className="mt-1 w-full rounded-md border border-slate-200 px-2.5 py-1.5 text-xs"
                    value={effectiveEnv}
                    onChange={(event) => setDebugEnv(event.target.value)}
                  >
                    <option value="">不使用环境（需填写完整 URL）</option>
                    {environments.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name} - {item.base_url}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex gap-2">
                  <select
                    className="w-24 rounded-md border border-slate-200 px-2 py-1.5 text-xs font-mono"
                    value={debugMethod}
                    onChange={(event) => setDebugMethod(event.target.value as HttpMethod)}
                  >
                    {methods.map((method) => (
                      <option key={method} value={method}>
                        {method}
                      </option>
                    ))}
                  </select>
                  <Input
                    className="h-8 flex-1 font-mono text-xs"
                    value={debugPath}
                    onChange={(event) => setDebugPath(event.target.value)}
                    placeholder="/api/v1/..."
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">
                    请求头（JSON，支持 {'{{变量}}'}）
                  </label>
                  <textarea
                    className="mt-1 h-20 w-full rounded-md border border-slate-200 p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                    value={debugHeaders}
                    onChange={(event) => setDebugHeaders(event.target.value)}
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Query 参数（JSON）</label>
                  <textarea
                    className="mt-1 h-16 w-full rounded-md border border-slate-200 p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                    value={debugParams}
                    onChange={(event) => setDebugParams(event.target.value)}
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">
                    请求体（JSON，GET/HEAD 忽略）
                  </label>
                  <textarea
                    className="mt-1 h-28 w-full rounded-md border border-slate-200 p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                    value={debugBody}
                    onChange={(event) => setDebugBody(event.target.value)}
                    placeholder='{"key": "value"}'
                  />
                </div>
                <Button size="sm" className="w-full" onClick={handleDebug} disabled={debugLoading}>
                  <Play className="mr-1.5 h-3.5 w-3.5" />
                  {debugLoading ? '发送中...' : '发送请求'}
                </Button>
              </div>

              <div className="space-y-3">
                <div className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
                  {debugResult ? (
                    debugResult.ok ? (
                      <StatusBadge variant="success">
                        {debugResult.status_code ?? 'OK'}
                      </StatusBadge>
                    ) : (
                      <StatusBadge variant="error">
                        {debugResult.status_code ?? '失败'}
                      </StatusBadge>
                    )
                  ) : (
                    <span className="text-xs text-slate-400">尚未发送请求</span>
                  )}
                  {debugResult && (
                    <span className="text-xs text-slate-500">
                      {debugResult.elapsed_ms} ms
                      {typeof debugResult.size === 'number' ? ` · ${debugResult.size} B` : ''}
                    </span>
                  )}
                </div>

                {debugResult?.error && (
                  <p className="rounded border border-red-100 bg-red-50 p-2 text-xs text-red-600">
                    {debugResult.error}
                  </p>
                )}

                <div>
                  <p className="mb-1 text-xs text-slate-400">响应体</p>
                  <pre className="h-64 overflow-auto whitespace-pre-wrap rounded bg-slate-900 p-2.5 font-mono text-[11px] leading-relaxed text-slate-100">
                    {debugResult
                      ? debugResult.json !== null && debugResult.json !== undefined
                        ? JSON.stringify(debugResult.json, null, 2)
                        : debugResult.body || '(空响应)'
                      : '点击左侧「发送请求」查看结果'}
                  </pre>
                </div>
                <div>
                  <p className="mb-1 text-xs text-slate-400">响应头</p>
                  <pre className="h-32 overflow-auto rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-600">
                    {debugResult?.headers
                      ? JSON.stringify(debugResult.headers, null, 2)
                      : '-'}
                  </pre>
                </div>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
