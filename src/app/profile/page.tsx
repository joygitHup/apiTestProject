'use client';

import { useEffect, useState } from 'react';
import { KeyRound, Loader2, Save, ShieldCheck } from 'lucide-react';
import { toast } from 'sonner';

import { LoadingState } from '@/components/data-state';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { useAuth } from '@/components/auth-provider';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { apiRequest } from '@/lib/api';

export default function ProfilePage() {
  const { user, loading, refresh, logout } = useAuth();
  const [form, setForm] = useState({ name: '', email: '', phone: '' });
  const [saving, setSaving] = useState(false);
  const [password, setPassword] = useState({
    old_password: '',
    new_password: '',
    confirm_password: '',
  });
  const [changing, setChanging] = useState(false);

  useEffect(() => {
    if (!user) return;
    setForm({
      name: user.name ?? '',
      email: user.email ?? '',
      phone: user.phone ?? '',
    });
  }, [user]);

  const handleSaveProfile = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    try {
      await apiRequest('/auth/me/', { method: 'PATCH', body: form });
      await refresh();
      toast.success('个人资料已更新');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleChangePassword = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (password.new_password !== password.confirm_password) {
      toast.error('两次输入的新密码不一致');
      return;
    }
    setChanging(true);
    try {
      await apiRequest('/auth/change-password/', {
        method: 'POST',
        body: password,
      });
      toast.success('密码已更新，请使用新密码重新登录');
      setPassword({ old_password: '', new_password: '', confirm_password: '' });
      logout();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '修改密码失败');
    } finally {
      setChanging(false);
    }
  };

  if (loading) {
    return (
      <div>
        <PageHeader title="个人中心" description="管理个人资料与登录密码" />
        <LoadingState />
      </div>
    );
  }

  return (
    <div>
      <PageHeader title="个人中心" description="管理个人资料与登录密码" />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-2">
          <h3 className="text-sm font-semibold text-slate-900">基本资料</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            账号与角色由管理员分配，个人可维护姓名、邮箱与联系方式
          </p>
          <form className="mt-4 space-y-4" onSubmit={handleSaveProfile}>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="text-sm font-medium text-slate-700">登录账号</label>
                <Input className="mt-1.5 font-mono" value={user?.username ?? ''} disabled />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">姓名</label>
                <Input
                  className="mt-1.5"
                  placeholder="请输入姓名"
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">邮箱</label>
                <Input
                  className="mt-1.5"
                  type="email"
                  placeholder="用于接收测试报告通知"
                  value={form.email}
                  onChange={(event) => setForm({ ...form, email: event.target.value })}
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">手机号</label>
                <Input
                  className="mt-1.5"
                  placeholder="选填"
                  value={form.phone}
                  onChange={(event) => setForm({ ...form, phone: event.target.value })}
                />
              </div>
            </div>
            <div className="flex justify-end">
              <Button type="submit" size="sm" disabled={saving}>
                {saving ? (
                  <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Save className="mr-1.5 h-3.5 w-3.5" />
                )}
                保存资料
              </Button>
            </div>
          </form>
        </div>

        <div className="space-y-4">
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
              <ShieldCheck className="h-4 w-4 text-blue-500" />
              角色与权限
            </h3>
            <div className="mt-3 space-y-2 text-xs text-slate-600">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">角色</span>
                <StatusBadge variant="info">{user?.role_name || '未分配'}</StatusBadge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">权限项</span>
                <span className="font-mono text-[11px]">{user?.permissions?.length ?? 0} 项</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">平台管理员</span>
                <span>{user?.is_platform_admin ? '是' : '否'}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">最近活跃</span>
                <span>{user?.last_active_at?.slice(0, 10) ?? '-'}</span>
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-3">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
            <KeyRound className="h-4 w-4 text-amber-500" />
            修改登录密码
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            修改成功后当前登录状态会失效，需要使用新密码重新登录
          </p>
          <form className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3" onSubmit={handleChangePassword}>
            <div>
              <label className="text-sm font-medium text-slate-700">原密码</label>
              <Input
                className="mt-1.5"
                type="password"
                autoComplete="current-password"
                value={password.old_password}
                onChange={(event) =>
                  setPassword({ ...password, old_password: event.target.value })
                }
                required
              />
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">新密码</label>
              <Input
                className="mt-1.5"
                type="password"
                autoComplete="new-password"
                placeholder="至少 8 位，含字母与数字"
                value={password.new_password}
                onChange={(event) =>
                  setPassword({ ...password, new_password: event.target.value })
                }
                required
              />
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">确认新密码</label>
              <Input
                className="mt-1.5"
                type="password"
                autoComplete="new-password"
                value={password.confirm_password}
                onChange={(event) =>
                  setPassword({ ...password, confirm_password: event.target.value })
                }
                required
              />
            </div>
            <div className="flex justify-end sm:col-span-3">
              <Button type="submit" size="sm" disabled={changing}>
                {changing && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />}
                修改密码
              </Button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
