'use client';

import { useEffect, useMemo, useState } from 'react';
import {
  Plus,
  Search,
  Eye,
  EyeOff,
  Trash2,
  PlugZap,
  Pencil,
  Copy,
} from 'lucide-react';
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
import { formatDateTime } from '@/lib/format';
import type { Environment, EnvironmentVariable } from '@/lib/types';
import { cn } from '@/lib/utils';

const authLabels: Record<string, string> = {
  none: '无',
  bearer: 'Bearer Token',
  basic: 'Basic Auth',
  api_key: 'API Key',
  oauth2: 'OAuth 2.0',
};

const emptyEnvForm = {
  name: '',
  label: '',
  base_url: '',
  timeout: 30,
  auth_type: 'none',
  is_active: true,
};

const emptyVarForm = {
  key: '',
  scope: '全局',
  is_secret: false,
  value: '',
  description: '',
};

export default function EnvironmentsPage() {
  const { selectedId, selected } = useProjects();
  const can = useCapability();
  const canWrite = can('environment:write');
  const canReveal = can('secret:reveal');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(8);
  const [varPage, setVarPage] = useState(1);
  const [varPageSize, setVarPageSize] = useState(10);
  const confirm = useConfirm();
  const envApi = useApi<Paginated<Environment>>(
    selectedId
      ? `/environments/?project=${selectedId}&page=${page}&page_size=${pageSize}`
      : null
  );
  const environments = useMemo(() => envApi.data?.results ?? [], [envApi.data]);

  const [activeEnvId, setActiveEnvId] = useState<number | null>(null);
  const [search, setSearch] = useState('');
  const [revealed, setRevealed] = useState<Record<number, string>>({});
  const [envOpen, setEnvOpen] = useState(false);
  const [varOpen, setVarOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingEnvId, setEditingEnvId] = useState<number | null>(null);
  const [editingVarId, setEditingVarId] = useState<number | null>(null);
  const [envForm, setEnvForm] = useState(emptyEnvForm);
  const [varForm, setVarForm] = useState(emptyVarForm);

  useEffect(() => {
    if (activeEnvId === null || !environments.some((item) => item.id === activeEnvId)) {
      setActiveEnvId(environments[0]?.id ?? null);
    }
  }, [environments, activeEnvId]);

  useEffect(() => {
    setVarPage(1);
  }, [activeEnvId, search]);

  const activeEnv = environments.find((item) => item.id === activeEnvId) ?? null;
  const varApi = useApi<EnvironmentVariable[]>(
    activeEnvId ? `/environments/${activeEnvId}/variables/` : null
  );
  const variables = (varApi.data ?? []).filter(
    (item) =>
      item.key.toLowerCase().includes(search.toLowerCase()) ||
      item.scope.toLowerCase().includes(search.toLowerCase())
  );
  const pagedVariables = variables.slice(
    (varPage - 1) * varPageSize,
    varPage * varPageSize
  );

  const openCreateEnv = () => {
    setEditingEnvId(null);
    setEnvForm(emptyEnvForm);
    setEnvOpen(true);
  };

  const openEditEnv = (environment: Environment) => {
    setEditingEnvId(environment.id);
    setEnvForm({
      name: environment.name,
      label: environment.label,
      base_url: environment.base_url,
      timeout: environment.timeout,
      auth_type: environment.auth_type,
      is_active: environment.is_active,
    });
    setEnvOpen(true);
  };

  const handleSubmitEnv = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedId) return;
    setSaving(true);
    try {
      const body = { ...envForm, timeout: Number(envForm.timeout) };
      if (editingEnvId) {
        await apiRequest(`/environments/${editingEnvId}/`, {
          method: 'PATCH',
          body,
        });
        toast.success('环境已更新');
        setEnvOpen(false);
        envApi.refresh();
      } else {
        const created = await apiRequest<Environment>('/environments/', {
          method: 'POST',
          body: { ...body, project: selectedId },
        });
        toast.success('环境创建成功');
        setEnvOpen(false);
        setEnvForm(emptyEnvForm);
        await envApi.refresh();
        setActiveEnvId(created.id);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteEnv = async (environment: Environment) => {
    const confirmed = await confirm({
      title: '删除环境',
      description: `确认删除环境「${environment.name}」及其变量？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/environments/${environment.id}/`, { method: 'DELETE' });
      toast.success('环境已删除');
      if (activeEnvId === environment.id) setActiveEnvId(null);
      envApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const handleDuplicateEnv = async (environment: Environment) => {
    try {
      const created = await apiRequest<Environment>(
        `/environments/${environment.id}/duplicate/`,
        { method: 'POST' }
      );
      toast.success('环境已复制');
      await envApi.refresh();
      setActiveEnvId(created.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '复制失败');
    }
  };

  const openAddVar = () => {
    setEditingVarId(null);
    setVarForm(emptyVarForm);
    setVarOpen(true);
  };

  const openEditVar = async (variable: EnvironmentVariable) => {
    setEditingVarId(variable.id);
    setVarForm({
      key: variable.key,
      scope: variable.scope,
      is_secret: variable.is_secret,
      value: '',
      description: variable.description,
    });
    setVarOpen(true);
    if (!variable.is_secret) {
      // 明文变量直接回填，避免编辑时重新手输
      setVarForm((prev) => ({ ...prev, value: variable.display_value }));
      return;
    }
    if (!activeEnvId || !canReveal) return;
    try {
      const data = await apiRequest<{ value: string }>(
        `/environments/${activeEnvId}/variables/${variable.id}/reveal/`,
        { method: 'POST' }
      );
      setVarForm((prev) => ({ ...prev, value: data.value }));
    } catch {
      // 读取失败时保持留空，用户可选择不修改原密钥
    }
  };

  const handleSubmitVar = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeEnvId) return;
    setSaving(true);
    try {
      const payload: Record<string, string | boolean> = { ...varForm };
      // 仅密钥变量允许留空表示不修改；明文变量留空即为清空
      if (editingVarId && varForm.is_secret && !payload.value) delete payload.value;
      if (editingVarId) {
        await apiRequest(`/environments/${activeEnvId}/variables/${editingVarId}/`, {
          method: 'PATCH',
          body: payload,
        });
        toast.success('变量已更新');
      } else {
        await apiRequest(`/environments/${activeEnvId}/variables/`, {
          method: 'POST',
          body: payload,
        });
        toast.success('变量已保存');
      }
      setVarOpen(false);
      setVarForm(emptyVarForm);
      setEditingVarId(null);
      varApi.refresh();
      envApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const toggleReveal = async (variable: EnvironmentVariable) => {
    if (revealed[variable.id] !== undefined) {
      setRevealed((prev) => {
        const next = { ...prev };
        delete next[variable.id];
        return next;
      });
      return;
    }
    if (!variable.is_secret) {
      // 明文变量本地直接展开，无需请求后端
      setRevealed((prev) => ({ ...prev, [variable.id]: variable.display_value }));
      return;
    }
    if (!activeEnvId) return;
    if (!canReveal) {
      toast.error('当前角色无权限查看密钥明文');
      return;
    }
    try {
      const data = await apiRequest<{ value: string }>(
        `/environments/${activeEnvId}/variables/${variable.id}/reveal/`,
        { method: 'POST' }
      );
      setRevealed((prev) => ({ ...prev, [variable.id]: data.value }));
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '查看失败');
    }
  };

  const handleDeleteVar = async (variable: EnvironmentVariable) => {
    if (!activeEnvId) return;
    const confirmed = await confirm({
      title: '删除环境变量',
      description: `确认删除变量 ${variable.key}？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/environments/${activeEnvId}/variables/${variable.id}/`, {
        method: 'DELETE',
      });
      toast.success('变量已删除');
      varApi.refresh();
      envApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const handleTestConnection = async (environment: Environment) => {
    try {
      const result = await apiRequest<{ ok: boolean; status_code?: number; error?: string; elapsed_ms: number }>(
        `/environments/${environment.id}/test-connection/`,
        { method: 'POST' }
      );
      if (result.ok) {
        toast.success(`连接成功：HTTP ${result.status_code}，${result.elapsed_ms}ms`);
      } else {
        toast.error(`连接失败：${result.error ?? '未知错误'}`);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '连接测试失败');
    }
  };

  if (!selectedId) {
    return (
      <div>
        <PageHeader title="环境配置" description="管理多环境配置、全局变量与密钥" />
        <EmptyState message="请先创建并选择项目" hint="项目用于隔离环境、接口与用例" />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="环境配置"
        description={`管理 ${selected?.name ?? ''} 的环境、全局变量与密钥`}
        actions={
          <Dialog open={envOpen} onOpenChange={setEnvOpen}>
            {canWrite && (
              <Button size="sm" onClick={openCreateEnv}>
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                新建环境
              </Button>
            )}
            <DialogContent className="max-w-lg">
              <DialogHeader>
                <DialogTitle>{editingEnvId ? '编辑环境' : '新建环境'}</DialogTitle>
              </DialogHeader>
              <form className="space-y-4 pt-2" onSubmit={handleSubmitEnv}>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label className="text-sm font-medium text-slate-700">环境标识</label>
                    <Input
                      placeholder="如: test"
                      className="mt-1.5 font-mono"
                      value={envForm.name}
                      onChange={(event) => setEnvForm({ ...envForm, name: event.target.value })}
                      required
                    />
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">显示名称</label>
                    <Input
                      placeholder="如: 测试环境"
                      className="mt-1.5"
                      value={envForm.label}
                      onChange={(event) => setEnvForm({ ...envForm, label: event.target.value })}
                    />
                  </div>
                </div>
                <div>
                  <label className="text-sm font-medium text-slate-700">Base URL</label>
                  <Input
                    placeholder="https://api.example.com"
                    className="mt-1.5 font-mono"
                    value={envForm.base_url}
                    onChange={(event) => setEnvForm({ ...envForm, base_url: event.target.value })}
                    required
                  />
                </div>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label className="text-sm font-medium text-slate-700">超时时间(秒)</label>
                    <Input
                      type="number"
                      min={1}
                      className="mt-1.5"
                      value={envForm.timeout}
                      onChange={(event) =>
                        setEnvForm({ ...envForm, timeout: Number(event.target.value) })
                      }
                    />
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">鉴权方式</label>
                    <select
                      className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                      value={envForm.auth_type}
                      onChange={(event) =>
                        setEnvForm({ ...envForm, auth_type: event.target.value })
                      }
                    >
                      {Object.entries(authLabels).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <label className="flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={envForm.is_active}
                    onChange={(event) =>
                      setEnvForm({ ...envForm, is_active: event.target.checked })
                    }
                  />
                  启用该环境
                </label>
                <div className="flex justify-end gap-2 pt-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => setEnvOpen(false)}>
                    取消
                  </Button>
                  <Button type="submit" size="sm" disabled={saving}>
                    {saving ? '保存中...' : '保存'}
                  </Button>
                </div>
              </form>
            </DialogContent>
          </Dialog>
        }
      />

      {envApi.loading ? (
        <LoadingState />
      ) : envApi.error ? (
        <ErrorState message={envApi.error} onRetry={envApi.refresh} />
      ) : environments.length === 0 ? (
        <EmptyState message="暂无环境" hint="点击右上角新建环境" />
      ) : (
        <>
          <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
            {environments.map((environment) => (
              <div
                key={environment.id}
                role="button"
                tabIndex={0}
                onClick={() => setActiveEnvId(environment.id)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') setActiveEnvId(environment.id);
                }}
                className={cn(
                  'cursor-pointer rounded-lg border bg-white p-4 text-left transition-all hover:border-blue-200 hover:shadow-sm',
                  environment.id === activeEnvId
                    ? 'border-blue-400 ring-1 ring-blue-200'
                    : 'border-slate-200'
                )}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-sm font-semibold text-slate-900">
                    {environment.name}
                  </span>
                  {environment.is_active ? (
                    <StatusBadge variant="success">启用</StatusBadge>
                  ) : (
                    <StatusBadge variant="default">禁用</StatusBadge>
                  )}
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {environment.label || '未命名环境'}
                </p>
                <p className="mt-2 truncate font-mono text-[11px] text-slate-400">
                  {environment.base_url}
                </p>
                <div className="mt-3 flex items-center justify-between text-[11px] text-slate-400">
                  <span>鉴权: {authLabels[environment.auth_type] ?? environment.auth_type}</span>
                  <span>{environment.variable_count} 变量</span>
                </div>
                <div className="mt-2 flex items-center justify-between">
                  <span
                    role="button"
                    tabIndex={0}
                    onClick={(event) => {
                      event.stopPropagation();
                      handleTestConnection(environment);
                    }}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter') handleTestConnection(environment);
                    }}
                    className="flex items-center gap-1 text-[11px] text-blue-600 hover:text-blue-700"
                  >
                    <PlugZap className="h-3 w-3" />
                    连通性测试
                  </span>
                  <div className="flex items-center gap-0.5">
                    <button
                      type="button"
                      title="编辑环境"
                      onClick={(event) => {
                        event.stopPropagation();
                        openEditEnv(environment);
                      }}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      title="复制环境"
                      onClick={(event) => {
                        event.stopPropagation();
                        handleDuplicateEnv(environment);
                      }}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                    >
                      <Copy className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      title="删除环境"
                      onClick={(event) => {
                        event.stopPropagation();
                        handleDeleteEnv(environment);
                      }}
                      className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
          <DataPagination
            page={envApi.data?.page ?? page}
            pageSize={envApi.data?.page_size ?? pageSize}
            total={envApi.data?.count ?? 0}
            totalPages={envApi.data?.total_pages ?? 1}
            onPageChange={setPage}
            onPageSizeChange={(size) => {
              setPageSize(size);
              setPage(1);
            }}
            className="mb-6"
          />

          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">环境变量</h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  {activeEnv ? `${activeEnv.name} · ${activeEnv.label || '未命名'}` : '请选择环境'}
                  {activeEnv ? ` · 更新于 ${formatDateTime(activeEnv.updated_at)}` : ''}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <div className="relative w-56">
                  <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                  <Input
                    placeholder="搜索变量..."
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    className="h-8 pl-9 text-xs"
                  />
                </div>
                <Dialog open={varOpen} onOpenChange={setVarOpen}>
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8"
                    onClick={openAddVar}
                    disabled={!activeEnvId}
                  >
                    <Plus className="mr-1 h-3 w-3" />
                    添加变量
                  </Button>
                  <DialogContent className="max-w-lg">
                    <DialogHeader>
                      <DialogTitle>{editingVarId ? '编辑环境变量' : '添加环境变量'}</DialogTitle>
                    </DialogHeader>
                    <form className="space-y-4 pt-2" onSubmit={handleSubmitVar}>
                      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                        <div>
                          <label className="text-sm font-medium text-slate-700">变量名</label>
                          <Input
                            placeholder="如: AUTH_TOKEN"
                            className="mt-1.5 font-mono"
                            value={varForm.key}
                            onChange={(event) => setVarForm({ ...varForm, key: event.target.value })}
                            required
                          />
                        </div>
                        <div>
                          <label className="text-sm font-medium text-slate-700">作用域</label>
                          <Input
                            placeholder="全局"
                            className="mt-1.5"
                            value={varForm.scope}
                            onChange={(event) => setVarForm({ ...varForm, scope: event.target.value })}
                          />
                        </div>
                      </div>
                      <div>
                        <label className="text-sm font-medium text-slate-700">变量值</label>
                        {varForm.is_secret ? (
                          <Input
                            type="password"
                            placeholder={
                              editingVarId ? '留空则保持原密钥不变' : '请输入变量值'
                            }
                            className="mt-1.5 font-mono"
                            value={varForm.value}
                            onChange={(event) =>
                              setVarForm({ ...varForm, value: event.target.value })
                            }
                          />
                        ) : (
                          <textarea
                            placeholder="请输入变量值"
                            rows={3}
                            className="mt-1.5 w-full break-all rounded-md border border-slate-200 p-2.5 font-mono text-xs outline-none focus:border-blue-400"
                            value={varForm.value}
                            onChange={(event) =>
                              setVarForm({ ...varForm, value: event.target.value })
                            }
                          />
                        )}
                      </div>
                      <label className="flex items-center gap-2 text-sm text-slate-700">
                        <input
                          type="checkbox"
                          checked={varForm.is_secret}
                          onChange={(event) =>
                            setVarForm({ ...varForm, is_secret: event.target.checked })
                          }
                        />
                        作为密钥加密存储（界面脱敏）
                      </label>
                      <div className="flex justify-end gap-2 pt-2">
                        <Button type="button" variant="outline" size="sm" onClick={() => setVarOpen(false)}>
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
            </div>

            {varApi.loading ? (
              <LoadingState />
            ) : varApi.error ? (
              <ErrorState message={varApi.error} onRetry={varApi.refresh} />
            ) : variables.length === 0 ? (
              <EmptyState message="暂无环境变量" hint="添加鉴权 Token 等变量供执行引擎注入" />
            ) : (
              <table className="w-full">
                <thead>
                  <tr className="border-b border-slate-100">
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">变量名</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">变量值</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">作用域</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">加密</th>
                    <th className="px-5 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {pagedVariables.map((variable) => {
                    const revealedValue = revealed[variable.id];
                    const expanded = revealedValue !== undefined;
                    const shownValue = revealedValue ?? variable.display_value;
                    return (
                    <tr key={variable.id} className="border-b border-slate-50 hover:bg-slate-50/50">
                      <td className="px-5 py-2.5">
                        <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-700">
                          {variable.key}
                        </code>
                      </td>
                      <td className="px-5 py-2.5">
                        <div className="flex items-start gap-1.5">
                          <span
                            title={shownValue || ''}
                            className={cn(
                              'font-mono text-xs text-slate-600',
                              expanded
                                ? 'max-w-[520px] whitespace-normal break-all'
                                : 'block max-w-[320px] truncate'
                            )}
                          >
                            {shownValue || '-'}
                          </span>
                          <button
                            type="button"
                            title={
                              expanded
                                ? '收起'
                                : variable.is_secret
                                  ? canReveal
                                    ? '查看明文'
                                    : '无权限查看密钥明文'
                                  : '展开查看完整值'
                            }
                            onClick={() => toggleReveal(variable)}
                            className="shrink-0 rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                          >
                            {expanded ? (
                              <EyeOff className="h-3.5 w-3.5" />
                            ) : (
                              <Eye className="h-3.5 w-3.5" />
                            )}
                          </button>
                        </div>
                      </td>
                      <td className="px-5 py-2.5">
                        <span className="text-xs text-slate-500">{variable.scope}</span>
                      </td>
                      <td className="px-5 py-2.5">
                        {variable.is_secret ? (
                          <StatusBadge variant="warning">加密</StatusBadge>
                        ) : (
                          <StatusBadge variant="default">明文</StatusBadge>
                        )}
                      </td>
                      <td className="px-5 py-2.5">
                        <div className="flex items-center justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => openEditVar(variable)}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                            title="编辑变量"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteVar(variable)}
                            className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                            title="删除变量"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
            <div className="px-4 pb-3">
              <DataPagination
                page={varPage}
                pageSize={varPageSize}
                total={variables.length}
                totalPages={Math.max(1, Math.ceil(variables.length / varPageSize))}
                onPageChange={setVarPage}
                onPageSizeChange={(size) => {
                  setVarPageSize(size);
                  setVarPage(1);
                }}
                className="mt-0 rounded-none border-0 border-t border-slate-100 px-1"
              />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
