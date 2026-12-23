'use client';

import { useState } from 'react';
import {
  Plus,
  Mail,
  MessageSquare,
  Webhook,
  Trash2,
  Send,
} from 'lucide-react';
import { toast } from 'sonner';

import { EmptyState, ErrorState, LoadingState } from '@/components/data-state';
import { DataPagination } from '@/components/data-pagination';
import { useConfirm } from '@/components/confirm-provider';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Switch } from '@/components/ui/switch';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { useProjects } from '@/components/project-provider';
import { useApi } from '@/hooks/use-api';
import { apiRequest, type Paginated } from '@/lib/api';
import type { NotificationChannel } from '@/lib/types';

const typeLabels: Record<string, string> = {
  wechat_work: '企业微信',
  dingtalk: '钉钉',
  email: '邮件',
  webhook: 'Webhook',
};

const typeIcons: Record<string, typeof Mail> = {
  wechat_work: MessageSquare,
  dingtalk: MessageSquare,
  email: Mail,
  webhook: Webhook,
};

const eventOptions = ['执行完成', '执行失败'];

const emptyForm = {
  type: 'webhook',
  name: '',
  target: '',
  webhook_url: '',
  events: ['执行完成', '执行失败'] as string[],
  template: '',
  mention_owner: true,
  useProject: false,
};

export default function NotificationsPage() {
  const { selectedId } = useProjects();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const confirm = useConfirm();
  const channelApi = useApi<Paginated<NotificationChannel>>(
    `/notifications/?page=${page}&page_size=${pageSize}`
  );
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const channels = channelApi.data?.results ?? [];

  const toggleChannel = async (channel: NotificationChannel, enabled: boolean) => {
    try {
      await apiRequest(`/notifications/${channel.id}/`, {
        method: 'PATCH',
        body: { enabled },
      });
      toast.success(enabled ? '渠道已启用' : '渠道已禁用');
      channelApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '更新失败');
    }
  };

  const handleDelete = async (channel: NotificationChannel) => {
    const confirmed = await confirm({
      title: '删除通知渠道',
      description: `确认删除通知渠道 ${channel.name}？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/notifications/${channel.id}/`, { method: 'DELETE' });
      toast.success('渠道已删除');
      channelApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const handleTest = async (channel: NotificationChannel) => {
    try {
      await apiRequest(`/notifications/${channel.id}/test/`, { method: 'POST' });
      toast.success('测试消息已发送');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '发送失败');
    }
  };

  const handleCreate = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    try {
      await apiRequest('/notifications/', {
        method: 'POST',
        body: {
          type: form.type,
          name: form.name,
          target: form.target,
          webhook_url: form.webhook_url,
          events: form.events,
          template: form.template,
          mention_owner: form.mention_owner,
          project: form.useProject ? selectedId : null,
        },
      });
      toast.success('通知渠道已创建');
      setOpen(false);
      setForm(emptyForm);
      channelApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '创建失败');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="通知设置"
        description="配置执行结果通知渠道与触发事件"
        actions={
          <Button size="sm" onClick={() => setOpen(true)}>
            <Plus className="mr-1.5 h-3.5 w-3.5" />
            添加通知渠道
          </Button>
        }
      />

      <div className="mb-6">
        <h3 className="mb-3 text-sm font-semibold text-slate-900">通知渠道</h3>
        {channelApi.loading ? (
          <LoadingState />
        ) : channelApi.error ? (
          <ErrorState message={channelApi.error} onRetry={channelApi.refresh} />
        ) : channels.length === 0 ? (
          <EmptyState message="暂无通知渠道" hint="添加企业微信、钉钉、邮件或 Webhook 渠道" />
        ) : (
          <div className="space-y-3">
            {channels.map((channel) => {
              const Icon = typeIcons[channel.type] ?? Webhook;
              return (
                <div
                  key={channel.id}
                  className="flex items-center gap-4 rounded-lg border border-slate-200 bg-white p-4"
                >
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-100">
                    <Icon className="h-5 w-5 text-slate-600" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-slate-700">{channel.name}</span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                        {typeLabels[channel.type] ?? channel.type}
                      </span>
                      <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] text-blue-600">
                        {channel.project_name || '全局'}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate font-mono text-[11px] text-slate-400">
                      {channel.webhook_url || channel.target || '-'}
                    </p>
                    <div className="mt-1 flex gap-1">
                      {channel.events.map((item) => (
                        <StatusBadge key={item} variant="info">
                          {item}
                        </StatusBadge>
                      ))}
                    </div>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-7 text-xs"
                    onClick={() => handleTest(channel)}
                  >
                    <Send className="mr-1 h-3 w-3" />
                    测试
                  </Button>
                  <Switch
                    checked={channel.enabled}
                    onCheckedChange={(checked) => toggleChannel(channel, checked)}
                  />
                  <button
                    type="button"
                    onClick={() => handleDelete(channel)}
                    className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
        <DataPagination
          page={channelApi.data?.page ?? page}
          pageSize={channelApi.data?.page_size ?? pageSize}
          total={channelApi.data?.count ?? 0}
          totalPages={channelApi.data?.total_pages ?? 1}
          onPageChange={setPage}
          onPageSizeChange={(size) => {
            setPageSize(size);
            setPage(1);
          }}
        />
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-semibold text-slate-900">通知说明</h3>
        <ul className="mt-2 space-y-1 text-xs text-slate-500">
          <li>· 执行完成后由 Celery 任务自动分发通知，失败会附带通过率与耗时统计。</li>
          <li>· 企业微信 / 钉钉使用 Markdown 消息格式，Webhook 渠道发送 JSON 事件。</li>
          <li>· 邮件渠道需在 backend/.env 中配置 SMTP，未配置时使用控制台输出。</li>
        </ul>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>添加通知渠道</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleCreate}>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="text-sm font-medium text-slate-700">渠道类型</label>
                <select
                  className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                  value={form.type}
                  onChange={(event) => setForm({ ...form, type: event.target.value })}
                >
                  {Object.entries(typeLabels).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">渠道名称</label>
                <Input
                  placeholder="如: 测试团队群"
                  className="mt-1.5"
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                  required
                />
              </div>
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">
                {form.type === 'email' ? '收件邮箱' : 'Webhook 地址'}
              </label>
              <Input
                placeholder={
                  form.type === 'email' ? 'qa-team@company.com' : 'https://...'
                }
                className="mt-1.5 font-mono text-xs"
                value={form.type === 'email' ? form.target : form.webhook_url}
                onChange={(event) =>
                  setForm(
                    form.type === 'email'
                      ? { ...form, target: event.target.value }
                      : { ...form, webhook_url: event.target.value }
                  )
                }
                required
              />
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">触发事件</label>
              <div className="mt-1.5 flex gap-4">
                {eventOptions.map((event) => (
                  <label key={event} className="flex items-center gap-2 text-sm text-slate-700">
                    <input
                      type="checkbox"
                      checked={form.events.includes(event)}
                      onChange={(e) =>
                        setForm({
                          ...form,
                          events: e.target.checked
                            ? [...form.events, event]
                            : form.events.filter((item) => item !== event),
                        })
                      }
                    />
                    {event}
                  </label>
                ))}
              </div>
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={form.useProject}
                onChange={(event) => setForm({ ...form, useProject: event.target.checked })}
                disabled={!selectedId}
              />
              仅作用于当前项目
            </label>
            <div>
              <label className="text-sm font-medium text-slate-700">消息模板（可选）</label>
              <textarea
                className="mt-1.5 h-20 w-full rounded-md border border-slate-200 p-3 font-mono text-xs outline-none focus:border-blue-400"
                placeholder="留空使用默认模板，例如：执行 {name} 状态 {status}，通过率 {pass_rate}%"
                value={form.template}
                onChange={(event) => setForm({ ...form, template: event.target.value })}
              />
              <p className="mt-1 text-[11px] text-slate-400">
                可用占位符：
                {'{name} {code} {status} {total} {passed} {failed} {pass_rate} {environment} {owner}'}
              </p>
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={form.mention_owner}
                onChange={(event) =>
                  setForm({ ...form, mention_owner: event.target.checked })
                }
              />
              消息中提醒项目负责人
            </label>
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
    </div>
  );
}
