'use client';

import { useEffect, useState } from 'react';
import { Save, Users, Shield, Key, Database, Loader2, Pencil, Trash2, KeyRound, RefreshCw, Copy, Activity, X } from 'lucide-react';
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { useApi } from '@/hooks/use-api';
import { apiRequest, type Paginated } from '@/lib/api';
import { formatDateTime } from '@/lib/format';
import type {
  AuditLog,
  CapabilityGroup,
  CiToken,
  ExecutionSettings,
  Role,
  SchedulerStatus,
  SystemSettings,
  User,
} from '@/lib/types';

const roleColors: Record<string, string> = {
  管理员: 'bg-red-50 text-red-700 border-red-200',
  测试开发: 'bg-blue-50 text-blue-700 border-blue-200',
  测试工程师: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  只读: 'bg-slate-100 text-slate-600 border-slate-200',
};

const emptyUserForm = {
  username: '',
  name: '',
  email: '',
  password: '',
  role: '',
};

export default function SettingsPage() {
  const [userPage, setUserPage] = useState(1);
  const [userPageSize, setUserPageSize] = useState(10);
  const [auditPage, setAuditPage] = useState(1);
  const [auditPageSize, setAuditPageSize] = useState(20);
  const [auditSearch, setAuditSearch] = useState('');
  const confirm = useConfirm();
  const settingsApi = useApi<SystemSettings>('/system-settings/');
  const userApi = useApi<Paginated<User>>(
    `/auth/users/?page=${userPage}&page_size=${userPageSize}`
  );
  const roleApi = useApi<Paginated<Role>>('/auth/roles/?page_size=100');
  const capabilityApi = useApi<{ groups: CapabilityGroup[]; wildcard: string }>(
    '/auth/roles/capabilities/'
  );
  const [rolePerms, setRolePerms] = useState<Record<number, string[]>>({});
  const [savingRoleId, setSavingRoleId] = useState<number | null>(null);
  const auditQuery = `/audit-logs/?page=${auditPage}&page_size=${auditPageSize}${
    auditSearch ? `&search=${encodeURIComponent(auditSearch)}` : ''
  }`;
  const auditApi = useApi<Paginated<AuditLog>>(auditQuery);
  const schedulerApi = useApi<SchedulerStatus>('/scheduler/status/');
  const ciTokenApi = useApi<CiToken>('/system-settings/ci-token/');
  const [resettingToken, setResettingToken] = useState(false);

  const [execution, setExecution] = useState<ExecutionSettings | null>(null);
  const [security, setSecurity] = useState<SystemSettings['security'] | null>(null);
  const [notification, setNotification] = useState<SystemSettings['notification'] | null>(
    null
  );
  const [saving, setSaving] = useState(false);
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [userForm, setUserForm] = useState(emptyUserForm);
  const [editUser, setEditUser] = useState<User | null>(null);
  const [userEditForm, setUserEditForm] = useState({
    name: '',
    email: '',
    role: '',
    is_active: true,
  });
  const [resetUser, setResetUser] = useState<User | null>(null);
  const [newPassword, setNewPassword] = useState('');

  useEffect(() => {
    if (settingsApi.data) {
      setExecution(settingsApi.data.execution);
      setSecurity(settingsApi.data.security);
      setNotification(settingsApi.data.notification);
    }
  }, [settingsApi.data]);

  const users = userApi.data?.results ?? [];
  const roles = roleApi.data?.results ?? [];
  const logs = auditApi.data?.results ?? [];

  useEffect(() => {
    if (!roleApi.data) return;
    setRolePerms((prev) => {
      const next = { ...prev };
      for (const role of roleApi.data?.results ?? []) {
        if (!next[role.id]) next[role.id] = [...role.permissions];
      }
      return next;
    });
  }, [roleApi.data]);

  const toggleCapability = (roleId: number, code: string) => {
    setRolePerms((prev) => {
      const current = prev[roleId] ?? [];
      return {
        ...prev,
        [roleId]: current.includes(code)
          ? current.filter((item) => item !== code)
          : [...current, code],
      };
    });
  };

  const handleSaveRolePermissions = async (role: Role) => {
    setSavingRoleId(role.id);
    try {
      await apiRequest(`/auth/roles/${role.id}/`, {
        method: 'PATCH',
        body: { permissions: rolePerms[role.id] ?? [] },
      });
      toast.success(`角色「${role.name}」权限已保存`);
      roleApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSavingRoleId(null);
    }
  };

  const handleSave = async () => {
    if (!execution) return;
    setSaving(true);
    try {
      await apiRequest('/system-settings/', {
        method: 'PUT',
        body: {
          execution,
          security: security ?? undefined,
          notification: notification ?? undefined,
        },
      });
      toast.success('设置已保存');
      settingsApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleCreateUser = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setCreating(true);
    try {
      await apiRequest('/auth/users/', {
        method: 'POST',
        body: {
          username: userForm.username,
          name: userForm.name,
          email: userForm.email,
          password: userForm.password,
          role: userForm.role ? Number(userForm.role) : null,
          is_active: true,
        },
      });
      toast.success('成员创建成功');
      setOpen(false);
      setUserForm(emptyUserForm);
      userApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '创建失败');
    } finally {
      setCreating(false);
    }
  };

  const handleUpdateUser = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!editUser) return;
    setCreating(true);
    try {
      await apiRequest(`/auth/users/${editUser.id}/`, {
        method: 'PATCH',
        body: {
          name: userEditForm.name,
          email: userEditForm.email,
          role: userEditForm.role ? Number(userEditForm.role) : null,
          is_active: userEditForm.is_active,
        },
      });
      toast.success('成员信息已更新');
      setEditUser(null);
      userApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '更新失败');
    } finally {
      setCreating(false);
    }
  };

  const handleResetPassword = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!resetUser) return;
    setCreating(true);
    try {
      await apiRequest(`/auth/users/${resetUser.id}/reset-password/`, {
        method: 'POST',
        body: { password: newPassword },
      });
      toast.success('密码已重置');
      setResetUser(null);
      setNewPassword('');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '重置失败');
    } finally {
      setCreating(false);
    }
  };

  const handleCopyText = async (text: string) => {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      toast.success('已复制到剪贴板');
    } catch {
      toast.error('复制失败，请手动选择复制');
    }
  };

  const handleResetToken = async () => {
    setResettingToken(true);
    try {
      await apiRequest('/system-settings/ci-token/', { method: 'POST' });
      toast.success('CI 触发令牌已重新生成');
      ciTokenApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '重置失败');
    } finally {
      setResettingToken(false);
    }
  };

  const handleDeleteUser = async (user: User) => {    const confirmed = await confirm({
      title: '删除平台成员',
      description: `确认删除成员「${user.display_name || user.username}」？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/auth/users/${user.id}/`, { method: 'DELETE' });
      toast.success('成员已删除');
      userApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  return (
    <div>
      <PageHeader title="系统设置" description="管理平台配置、成员权限与审计日志" />

      <Tabs defaultValue="general">
        <TabsList className="mb-6">
          <TabsTrigger value="general">通用设置</TabsTrigger>
          <TabsTrigger value="members">成员管理</TabsTrigger>
          <TabsTrigger value="roles">角色权限</TabsTrigger>
          <TabsTrigger value="scheduler">调度状态</TabsTrigger>
          <TabsTrigger value="ci">CI 集成</TabsTrigger>
          <TabsTrigger value="audit">审计日志</TabsTrigger>
        </TabsList>

        <TabsContent value="general">
          {settingsApi.loading ? (
            <LoadingState />
          ) : settingsApi.error ? (
            <ErrorState message={settingsApi.error} onRetry={settingsApi.refresh} />
          ) : (
            <div className="space-y-6">
              <div className="rounded-lg border border-slate-200 bg-white p-5">
                <h3 className="mb-4 text-sm font-semibold text-slate-900">执行配置</h3>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label className="text-sm font-medium text-slate-700">默认超时时间(秒)</label>
                    <Input
                      type="number"
                      className="mt-1.5"
                      value={execution?.default_timeout ?? 30}
                      onChange={(event) =>
                        setExecution(
                          execution
                            ? { ...execution, default_timeout: Number(event.target.value) }
                            : execution
                        )
                      }
                    />
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">默认重试次数</label>
                    <Input
                      type="number"
                      className="mt-1.5"
                      value={execution?.default_retries ?? 3}
                      onChange={(event) =>
                        setExecution(
                          execution
                            ? { ...execution, default_retries: Number(event.target.value) }
                            : execution
                        )
                      }
                    />
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">并行执行数</label>
                    <Input
                      type="number"
                      className="mt-1.5"
                      value={execution?.parallel_workers ?? 4}
                      onChange={(event) =>
                        setExecution(
                          execution
                            ? { ...execution, parallel_workers: Number(event.target.value) }
                            : execution
                        )
                      }
                    />
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">报告保留天数</label>
                    <Input
                      type="number"
                      className="mt-1.5"
                      value={execution?.report_retention_days ?? 90}
                      onChange={(event) =>
                        setExecution(
                          execution
                            ? {
                                ...execution,
                                report_retention_days: Number(event.target.value),
                              }
                            : execution
                        )
                      }
                    />
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 bg-white p-5">
                <h3 className="mb-4 text-sm font-semibold text-slate-900">安全设置</h3>
                <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <label className="flex items-center gap-2 rounded-md border border-slate-200 p-3 text-xs text-slate-600">
                    <input
                      type="checkbox"
                      checked={security?.mask_secrets ?? true}
                      onChange={(event) =>
                        setSecurity(
                          security
                            ? { ...security, mask_secrets: event.target.checked }
                            : security
                        )
                      }
                    />
                    界面密钥脱敏
                  </label>
                  <div>
                    <label className="text-xs text-slate-500">密码最小长度</label>
                    <Input
                      type="number"
                      className="mt-1 h-8 text-xs"
                      value={security?.password_min_length ?? 8}
                      onChange={(event) =>
                        setSecurity(
                          security
                            ? { ...security, password_min_length: Number(event.target.value) }
                            : security
                        )
                      }
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-500">登录有效期(小时)</label>
                    <Input
                      type="number"
                      className="mt-1 h-8 text-xs"
                      value={security?.session_hours ?? 12}
                      onChange={(event) =>
                        setSecurity(
                          security
                            ? { ...security, session_hours: Number(event.target.value) }
                            : security
                        )
                      }
                    />
                  </div>
                </div>
                <div className="space-y-4">
                  <div className="flex items-center justify-between rounded-md border border-slate-200 p-3">
                    <div className="flex items-center gap-3">
                      <Key className="h-4 w-4 text-slate-400" />
                      <div>
                        <p className="text-sm font-medium text-slate-700">密钥加密存储</p>
                        <p className="text-xs text-slate-500">环境变量密钥使用 AES-256-GCM 加密落库</p>
                      </div>
                    </div>
                    <StatusBadge variant="success">已启用</StatusBadge>
                  </div>
                  <div className="flex items-center justify-between rounded-md border border-slate-200 p-3">
                    <div className="flex items-center gap-3">
                      <Shield className="h-4 w-4 text-slate-400" />
                      <div>
                        <p className="text-sm font-medium text-slate-700">操作审计</p>
                        <p className="text-xs text-slate-500">记录创建、修改、删除与执行操作</p>
                      </div>
                    </div>
                    <StatusBadge variant="success">已启用</StatusBadge>
                  </div>
                  <div className="flex items-center justify-between rounded-md border border-slate-200 p-3">
                    <div className="flex items-center gap-3">
                      <Database className="h-4 w-4 text-slate-400" />
                      <div>
                        <p className="text-sm font-medium text-slate-700">报告对象存储</p>
                        <p className="text-xs text-slate-500">Allure 结果归档至 MinIO，元数据保存在 PostgreSQL</p>
                      </div>
                    </div>
                    <StatusBadge variant="success">已启用</StatusBadge>
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 bg-white p-5">
                <h3 className="mb-4 text-sm font-semibold text-slate-900">通知设置</h3>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="flex items-center gap-2 rounded-md border border-slate-200 p-3 text-xs text-slate-600">
                    <input
                      type="checkbox"
                      checked={notification?.notify_on_success ?? false}
                      onChange={(event) =>
                        setNotification(
                          notification
                            ? { ...notification, notify_on_success: event.target.checked }
                            : notification
                        )
                      }
                    />
                    执行成功时发送通知
                  </label>
                  <label className="flex items-center gap-2 rounded-md border border-slate-200 p-3 text-xs text-slate-600">
                    <input
                      type="checkbox"
                      checked={notification?.notify_on_failure ?? false}
                      onChange={(event) =>
                        setNotification(
                          notification
                            ? { ...notification, notify_on_failure: event.target.checked }
                            : notification
                        )
                      }
                    />
                    执行失败时发送通知
                  </label>
                </div>
                <p className="mt-2 text-[11px] text-slate-400">
                  默认全部关闭，避免每次执行都发邮件；需要结果时可在「执行报告」里手动发送到指定邮箱。
                </p>
              </div>

              <div className="flex justify-end">
                <Button size="sm" onClick={handleSave} disabled={saving || !execution}>
                  {saving && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />}
                  <Save className="mr-1.5 h-3.5 w-3.5" />
                  保存设置
                </Button>
              </div>
            </div>
          )}
        </TabsContent>

        <TabsContent value="members">
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">平台成员</h3>
                <p className="mt-0.5 text-xs text-slate-500">管理平台账号与角色权限</p>
              </div>
              <Button size="sm" onClick={() => setOpen(true)}>
                <Users className="mr-1.5 h-3.5 w-3.5" />
                新增成员
              </Button>
            </div>
            {userApi.loading ? (
              <LoadingState />
            ) : userApi.error ? (
              <ErrorState message={userApi.error} onRetry={userApi.refresh} />
            ) : users.length === 0 ? (
              <EmptyState message="暂无成员" />
            ) : (
              <table className="w-full">
                <thead>
                  <tr className="border-b border-slate-100">
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">成员</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">邮箱</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">角色</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">最近活跃</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">状态</th>
                    <th className="px-5 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((user) => (
                    <tr key={user.id} className="border-b border-slate-50 hover:bg-slate-50/50">
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-2.5">
                          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-blue-100 text-xs font-medium text-blue-700">
                            {(user.display_name || user.username).slice(0, 1)}
                          </div>
                          <div>
                            <div className="text-sm font-medium text-slate-700">
                              {user.display_name || user.username}
                            </div>
                            <div className="font-mono text-[11px] text-slate-400">
                              {user.username}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-500">{user.email || '-'}</td>
                      <td className="px-5 py-3">
                        <span
                          className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                            roleColors[user.role_name ?? ''] ?? 'border-slate-200 bg-slate-50 text-slate-600'
                          }`}
                        >
                          {user.role_name || '未分配'}
                        </span>
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-500">
                        {user.last_active_at ? formatDateTime(user.last_active_at) : '-'}
                      </td>
                      <td className="px-5 py-3">
                        {user.is_active ? (
                          <StatusBadge variant="success">正常</StatusBadge>
                        ) : (
                          <StatusBadge variant="default">禁用</StatusBadge>
                        )}
                      </td>
                      <td className="px-5 py-3">
                        <div className="flex items-center justify-end gap-0.5">
                          <button
                            type="button"
                            title="编辑成员"
                            onClick={() => {
                              setEditUser(user);
                              setUserEditForm({
                                name: user.display_name || '',
                                email: user.email || '',
                                role: user.role ? String(user.role) : '',
                                is_active: user.is_active ?? true,
                              });
                            }}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            title="重置密码"
                            onClick={() => setResetUser(user)}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                          >
                            <KeyRound className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            title="删除成员"
                            onClick={() => handleDeleteUser(user)}
                            className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <div className="px-4 pb-3">
              <DataPagination
                page={userApi.data?.page ?? userPage}
                pageSize={userApi.data?.page_size ?? userPageSize}
                total={userApi.data?.count ?? 0}
                totalPages={userApi.data?.total_pages ?? 1}
                onPageChange={setUserPage}
                onPageSizeChange={(size) => {
                  setUserPageSize(size);
                  setUserPage(1);
                }}
                className="mt-0 rounded-none border-0 border-t border-slate-100 px-1"
              />
            </div>
          </div>
        </TabsContent>

        <TabsContent value="roles">
          {roleApi.loading || capabilityApi.loading ? (
            <LoadingState />
          ) : roleApi.error ? (
            <ErrorState message={roleApi.error} onRetry={roleApi.refresh} />
          ) : capabilityApi.error ? (
            <ErrorState message={capabilityApi.error} onRetry={capabilityApi.refresh} />
          ) : (
            <div className="space-y-4">
              {roles.map((role) => {
                const perms = rolePerms[role.id] ?? [];
                const isAdminRole = role.code === 'admin';
                const groups = capabilityApi.data?.groups ?? [];
                const knownCodes = new Set(
                  groups.flatMap((group) => group.items.map((item) => item.code))
                );
                // 通配（*、资源:*）不在能力清单中，单独展示，避免"已选 N 项却只看到几个勾"
                const wildcards = perms.filter(
                  (code) => code === '*' || !knownCodes.has(code)
                );
                return (
                  <div key={role.id} className="rounded-lg border border-slate-200 bg-white p-5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-semibold text-slate-900">{role.name}</h3>
                      <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-500">
                        {role.code}
                      </code>
                      {role.is_system && <StatusBadge variant="info">系统内置</StatusBadge>}
                      <span className="text-xs text-slate-400">
                        {role.user_count ?? 0} 个成员 · 已选 {perms.length} 项
                      </span>
                      <div className="ml-auto flex items-center gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          className="h-7 text-xs"
                          disabled={isAdminRole}
                          onClick={() =>
                            setRolePerms((prev) => ({ ...prev, [role.id]: [] }))
                          }
                        >
                          清空
                        </Button>
                        <Button
                          size="sm"
                          className="h-7 text-xs"
                          disabled={isAdminRole || savingRoleId === role.id}
                          onClick={() => handleSaveRolePermissions(role)}
                        >
                          {savingRoleId === role.id ? (
                            <Loader2 className="mr-1.5 h-3 w-3 animate-spin" />
                          ) : null}
                          保存权限
                        </Button>
                      </div>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {role.description || '暂无说明'}
                    </p>
                    {isAdminRole ? (
                      <p className="mt-3 rounded bg-amber-50 px-3 py-2 text-xs text-amber-700">
                        管理员角色默认拥有全部权限（*），不可修改。
                      </p>
                    ) : (
                      <div className="mt-3 space-y-2 rounded border border-slate-100 bg-slate-50/60 p-3">
                        {groups.map((group) => (
                          <div
                            key={group.module}
                            className="flex flex-wrap items-center gap-x-4 gap-y-1.5"
                          >
                            <span className="w-20 shrink-0 text-xs text-slate-400">
                              {group.module}
                            </span>
                            {group.items.map((item) => (
                              <label
                                key={item.code}
                                className="flex items-center gap-1.5 text-xs text-slate-600"
                              >
                                <input
                                  type="checkbox"
                                  className="h-3.5 w-3.5"
                                  checked={perms.includes(item.code)}
                                  onChange={() => toggleCapability(role.id, item.code)}
                                />
                                {item.label}
                              </label>
                            ))}
                          </div>
                        ))}
                        {wildcards.length > 0 && (
                          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-slate-200 pt-2">
                            <span className="w-20 shrink-0 text-xs text-slate-400">通配</span>
                            <div className="flex flex-wrap items-center gap-1.5">
                              {wildcards.map((code) => (
                                <span
                                  key={code}
                                  className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-1.5 py-0.5 font-mono text-[11px] text-blue-700"
                                >
                                  {code === '*' ? '* 全部权限' : code}
                                  <button
                                    type="button"
                                    title="移除该通配权限"
                                    onClick={() => toggleCapability(role.id, code)}
                                    className="text-blue-400 transition-colors hover:text-blue-700"
                                  >
                                    <X className="h-3 w-3" />
                                  </button>
                                </span>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </TabsContent>

        <TabsContent value="scheduler">
          <div className="space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <p className="text-[11px] text-slate-400">Celery Worker</p>
                <div className="mt-1.5 flex items-center gap-2">
                  {schedulerApi.loading ? (
                    <span className="text-xs text-slate-400">检测中...</span>
                  ) : (
                    <>
                      <StatusBadge
                        variant={schedulerApi.data?.worker_online ? 'success' : 'error'}
                      >
                        {schedulerApi.data?.worker_online ? '在线' : '未运行'}
                      </StatusBadge>
                      <span className="text-xs text-slate-500">
                        {schedulerApi.data?.workers.length ?? 0} 个节点
                      </span>
                    </>
                  )}
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <p className="text-[11px] text-slate-400">队列积压</p>
                <p className="mt-1 text-xl font-bold text-slate-900">
                  {schedulerApi.data?.queue_length ?? 0}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <p className="text-[11px] text-slate-400">执行中任务</p>
                <p className="mt-1 text-xl font-bold text-slate-900">
                  {schedulerApi.data?.active_runs ?? 0}
                </p>
              </div>
            </div>

            {!schedulerApi.loading && !schedulerApi.data?.worker_online && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-700">
                <p className="font-medium">定时执行依赖 Celery Worker 与 Beat 常驻进程</p>
                <p className="mt-1 text-amber-600">
                  当前未检测到 Worker，定时套件不会被调度；请按下面命令启动（backend 目录）：
                </p>
                <pre className="mt-2 overflow-x-auto rounded bg-white/70 p-2.5 font-mono text-[11px] leading-relaxed text-amber-800">
{`.\\venv\\Scripts\\celery.exe -A config worker -l info -P solo
.\\.venv\\Scripts\\celery.exe -A config beat -l info -s var/celerybeat-schedule`}
                </pre>
              </div>
            )}

            <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
              <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">定时套件</h3>
                  <p className="mt-0.5 text-xs text-slate-500">
                    查看 Cron 表达式与下一次执行时间，末次结果来自执行报告
                  </p>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => schedulerApi.refresh()}
                  disabled={schedulerApi.loading}
                >
                  <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                  刷新
                </Button>
              </div>
              {schedulerApi.loading ? (
                <LoadingState />
              ) : schedulerApi.error ? (
                <ErrorState message={schedulerApi.error} onRetry={schedulerApi.refresh} />
              ) : (schedulerApi.data?.scheduled_suites.length ?? 0) === 0 ? (
                <EmptyState message="暂无启用定时的套件" hint="在测试套件中配置 Cron 并启用定时" />
              ) : (
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-slate-100">
                      <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">套件</th>
                      <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">项目</th>
                      <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">环境</th>
                      <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">Cron</th>
                      <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">下次执行</th>
                      <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">最近结果</th>
                    </tr>
                  </thead>
                  <tbody>
                    {schedulerApi.data?.scheduled_suites.map((suite) => (
                      <tr key={suite.id} className="border-b border-slate-50 hover:bg-slate-50/50">
                        <td className="px-5 py-2.5 text-sm text-slate-700">{suite.name}</td>
                        <td className="px-5 py-2.5 text-xs text-slate-500">{suite.project || '-'}</td>
                        <td className="px-5 py-2.5 text-xs text-slate-500">
                          {suite.environment || '未绑定'}
                        </td>
                        <td className="px-5 py-2.5">
                          <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                            {suite.schedule_cron}
                          </code>
                        </td>
                        <td className="px-5 py-2.5 text-xs text-slate-600">
                          {formatDateTime(suite.next_run_at)}
                        </td>
                        <td className="px-5 py-2.5 text-xs text-slate-500">
                          {suite.last_status || '-'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h3 className="mb-3 text-sm font-semibold text-slate-900">Beat 周期任务</h3>
              <div className="space-y-2">
                {(schedulerApi.data?.beat_tasks ?? []).map((task) => (
                  <div
                    key={task.name}
                    className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-2"
                  >
                    <div className="flex items-center gap-2">
                      <Activity className="h-3.5 w-3.5 text-blue-500" />
                      <span className="text-xs text-slate-700">{task.name}</span>
                      <code className="font-mono text-[11px] text-slate-400">{task.task}</code>
                    </div>
                    <span className="text-[11px] text-slate-500">
                      每 {task.schedule ? Math.round(Number(task.schedule)) : '-'} 秒
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </TabsContent>

        <TabsContent value="ci">
          <div className="space-y-5">
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900">CI 触发令牌</h3>
              <p className="mt-1 text-xs text-slate-500">
                流水线携带该令牌调用 <code className="font-mono">/api/v1/runs/ci-trigger/</code> 即可触发执行，无需登录态。
              </p>
              <div className="mt-3 flex items-center gap-2">
                <code className="min-w-0 flex-1 truncate rounded border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs text-slate-600">
                  {ciTokenApi.loading ? '加载中...' : ciTokenApi.data?.token || '未生成'}
                </code>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => handleCopyText(ciTokenApi.data?.token ?? '')}
                >
                  <Copy className="mr-1 h-3.5 w-3.5" />
                  复制
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={resettingToken}
                  onClick={handleResetToken}
                >
                  {resettingToken ? (
                    <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <RefreshCw className="mr-1 h-3.5 w-3.5" />
                  )}
                  重新生成
                </Button>
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900">调用示例</h3>
              <p className="mt-1 text-xs text-slate-500">按套件触发（套件需已绑定执行环境）</p>
              <pre className="mt-2 overflow-x-auto rounded bg-slate-900 p-3 font-mono text-[11px] leading-relaxed text-slate-100">
{`curl -X POST http://127.0.0.1:8000/api/v1/runs/ci-trigger/ \\
  -H "Content-Type: application/json" \\
  -H "X-API-Token: ${ciTokenApi.data?.token ?? '<CI_TOKEN>'}" \\
  -d '{"suite": 5}'`}
              </pre>
              <p className="mt-4 text-xs text-slate-500">按用例触发（需指定执行环境）</p>
              <pre className="mt-2 overflow-x-auto rounded bg-slate-900 p-3 font-mono text-[11px] leading-relaxed text-slate-100">
{`curl -X POST http://127.0.0.1:8000/api/v1/runs/ci-trigger/ \\
  -H "Content-Type: application/json" \\
  -H "X-API-Token: ${ciTokenApi.data?.token ?? '<CI_TOKEN>'}" \\
  -d '{"environment": 11, "cases": [8]}'`}
              </pre>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900">Jenkins 流水线示例</h3>
              <p className="mt-1 text-xs text-slate-500">
                令牌建议存放在 Jenkins 凭据中（类型 Secret text，ID 与下方 credentials 保持一致），流水线内用环境变量注入，避免明文散落。
              </p>
              <pre className="mt-2 overflow-x-auto rounded bg-slate-900 p-3 font-mono text-[11px] leading-relaxed text-slate-100">
{`pipeline {
  agent any
  environment {
    APITEST_BASE_URL  = 'http://127.0.0.1:8000'
    APITEST_CI_TOKEN  = credentials('apitest-ci-token')
    APITEST_SUITE_ID  = '5'
  }
  stages {
    stage('接口与 UI 自动化测试') {
      steps {
        sh '''
          curl -fsS -X POST "$APITEST_BASE_URL/api/v1/runs/ci-trigger/" \\
            -H "Content-Type: application/json" \\
            -H "X-API-Token: $APITEST_CI_TOKEN" \\
            -d "{\\"suite\\": $APITEST_SUITE_ID}" | tee trigger.json
        '''
      }
    }
    stage('轮询执行结果') {
      steps {
        sh '''
          RUN_ID=$(sed -n 's/.*"run_id":\\([0-9]*\\).*/\\1/p' trigger.json)
          for i in $(seq 1 60); do
            STATUS=$(curl -fsS -H "X-API-Token: $APITEST_CI_TOKEN" \\
              "$APITEST_BASE_URL/api/v1/runs/$RUN_ID/progress/" |
              sed -n 's/.*"status":"\\([a-z]*\\)".*/\\1/p')
            case "$STATUS" in
              passed|cancelled) break ;;
              failed|error) exit 1 ;;
            esac
            sleep 10
          done
        '''
      }
    }
  }
}`}
              </pre>
              <p className="mt-3 text-xs text-slate-500">
                企业微信/钉钉通知渠道已支持配置与测试发送，真实 Webhook 接入留待后续；执行失败重试策略暂未启用。
              </p>
            </div>
          </div>
        </TabsContent>

        <TabsContent value="audit">
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <div className="flex items-start justify-between border-b border-slate-100 px-5 py-4">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">操作审计日志</h3>
                <p className="mt-0.5 text-xs text-slate-500">记录平台关键操作，便于追溯</p>
              </div>
              <Input
                placeholder="搜索操作人/操作/对象"
                className="h-8 w-56 text-xs"
                value={auditSearch}
                onChange={(event) => {
                  setAuditSearch(event.target.value);
                  setAuditPage(1);
                }}
              />
            </div>
            {auditApi.loading ? (
              <LoadingState />
            ) : auditApi.error ? (
              <ErrorState message={auditApi.error} onRetry={auditApi.refresh} />
            ) : logs.length === 0 ? (
              <EmptyState message="暂无匹配的审计日志" />
            ) : (
              <table className="w-full">
                <thead>
                  <tr className="border-b border-slate-100">
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">时间</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">操作人</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">操作</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">对象</th>
                    <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">IP</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((log) => (
                    <tr key={log.id} className="border-b border-slate-50 hover:bg-slate-50/50">
                      <td className="px-5 py-2.5 font-mono text-xs text-slate-500">
                        {formatDateTime(log.created_at)}
                      </td>
                      <td className="px-5 py-2.5 text-sm text-slate-700">{log.username || '-'}</td>
                      <td className="px-5 py-2.5">
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">
                          {log.action}
                        </span>
                      </td>
                      <td className="px-5 py-2.5 text-xs text-slate-600">{log.target_name || '-'}</td>
                      <td className="px-5 py-2.5 font-mono text-xs text-slate-400">{log.ip || '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <div className="px-4 pb-3">
              <DataPagination
                page={auditApi.data?.page ?? auditPage}
                pageSize={auditApi.data?.page_size ?? auditPageSize}
                total={auditApi.data?.count ?? 0}
                totalPages={auditApi.data?.total_pages ?? 1}
                onPageChange={setAuditPage}
                onPageSizeChange={(size) => {
                  setAuditPageSize(size);
                  setAuditPage(1);
                }}
                className="mt-0 rounded-none border-0 border-t border-slate-100 px-1"
              />
            </div>
          </div>
        </TabsContent>
      </Tabs>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>新增平台成员</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleCreateUser}>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="text-sm font-medium text-slate-700">登录账号</label>
                <Input
                  className="mt-1.5"
                  value={userForm.username}
                  onChange={(event) => setUserForm({ ...userForm, username: event.target.value })}
                  required
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">姓名</label>
                <Input
                  className="mt-1.5"
                  value={userForm.name}
                  onChange={(event) => setUserForm({ ...userForm, name: event.target.value })}
                />
              </div>
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">邮箱</label>
              <Input
                type="email"
                className="mt-1.5"
                value={userForm.email}
                onChange={(event) => setUserForm({ ...userForm, email: event.target.value })}
              />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="text-sm font-medium text-slate-700">初始密码</label>
                <Input
                  type="password"
                  className="mt-1.5"
                  value={userForm.password}
                  onChange={(event) => setUserForm({ ...userForm, password: event.target.value })}
                  placeholder="至少 8 位"
                  required
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">角色</label>
                <select
                  className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                  value={userForm.role}
                  onChange={(event) => setUserForm({ ...userForm, role: event.target.value })}
                  required
                >
                  <option value="">请选择角色</option>
                  {roles.map((role) => (
                    <option key={role.id} value={role.id}>
                      {role.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setOpen(false)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={creating}>
                {creating && <Loader2 className="mr-1 h-3 w-3 animate-spin" />}
                创建
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(editUser)} onOpenChange={(value) => !value && setEditUser(null)}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>编辑成员</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleUpdateUser}>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="text-sm font-medium text-slate-700">姓名</label>
                <Input
                  className="mt-1.5"
                  value={userEditForm.name}
                  onChange={(event) =>
                    setUserEditForm({ ...userEditForm, name: event.target.value })
                  }
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">邮箱</label>
                <Input
                  type="email"
                  className="mt-1.5"
                  value={userEditForm.email}
                  onChange={(event) =>
                    setUserEditForm({ ...userEditForm, email: event.target.value })
                  }
                />
              </div>
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">角色</label>
              <select
                className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                value={userEditForm.role}
                onChange={(event) =>
                  setUserEditForm({ ...userEditForm, role: event.target.value })
                }
              >
                <option value="">未分配</option>
                {roles.map((role) => (
                  <option key={role.id} value={role.id}>
                    {role.name}
                  </option>
                ))}
              </select>
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={userEditForm.is_active}
                onChange={(event) =>
                  setUserEditForm({ ...userEditForm, is_active: event.target.checked })
                }
              />
              账号启用
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setEditUser(null)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={creating}>
                {creating && <Loader2 className="mr-1 h-3 w-3 animate-spin" />}
                保存
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(resetUser)} onOpenChange={(value) => !value && setResetUser(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>重置密码</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleResetPassword}>
            <p className="text-xs text-slate-500">
              为成员「{resetUser?.display_name || resetUser?.username}」设置新密码。
            </p>
            <div>
              <label className="text-sm font-medium text-slate-700">新密码</label>
              <Input
                type="password"
                className="mt-1.5"
                placeholder="至少 8 位"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                required
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setResetUser(null)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={creating}>
                {creating && <Loader2 className="mr-1 h-3 w-3 animate-spin" />}
                确认重置
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
