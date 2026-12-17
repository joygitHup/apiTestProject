'use client';

import { useState } from 'react';
import { Plus, Trash2, Bell, Mail, MessageSquare, Globe, Webhook, TestTube } from 'lucide-react';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Switch } from '@/components/ui/switch';

interface NotificationChannel {
  id: number;
  type: 'wechat_work' | 'dingtalk' | 'email' | 'webhook';
  name: string;
  enabled: boolean;
  target: string;
  events: string[];
}

const channels: NotificationChannel[] = [
  { id: 1, type: 'wechat_work', name: '测试团队群', enabled: true, target: '测试部-自动化通知群', events: ['执行完成', '执行失败'] },
  { id: 2, type: 'dingtalk', name: '研发通知群', enabled: true, target: '研发中心-质量通知', events: ['执行失败'] },
  { id: 3, type: 'email', name: '邮件通知', enabled: true, target: 'qa-team@company.com', events: ['执行完成', '执行失败', '定时报告'] },
  { id: 4, type: 'webhook', name: 'CI 回调', enabled: false, target: 'https://ci.example.com/webhook/test', events: ['执行完成'] },
];

const channelIcons = {
  wechat_work: MessageSquare,
  dingtalk: MessageSquare,
  email: Mail,
  webhook: Webhook,
};

const channelLabels = {
  wechat_work: '企业微信',
  dingtalk: '钉钉',
  email: '邮件',
  webhook: 'Webhook',
};

export default function NotificationsPage() {
  const [channelStates, setChannelStates] = useState<Record<number, boolean>>(
    Object.fromEntries(channels.map((c) => [c.id, c.enabled]))
  );

  const toggleChannel = (id: number) => {
    setChannelStates((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div>
      <PageHeader
        title="通知设置"
        description="配置执行结果通知渠道与模板"
        actions={
          <Button size="sm">
            <Plus className="mr-1.5 h-3.5 w-3.5" />
            添加通知渠道
          </Button>
        }
      />

      {/* Notification Channels */}
      <div className="mb-6">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">通知渠道</h3>
        <div className="space-y-3">
          {channels.map((channel) => {
            const Icon = channelIcons[channel.type];
            const isEnabled = channelStates[channel.id];
            return (
              <div
                key={channel.id}
                className="flex items-center gap-4 rounded-lg border border-slate-200 bg-white p-4"
              >
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-100">
                  <Icon className="h-5 w-5 text-slate-600" />
                </div>
                <div className="flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-slate-700">{channel.name}</span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                      {channelLabels[channel.type]}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500">{channel.target}</p>
                  <div className="mt-1.5 flex gap-1">
                    {channel.events.map((event) => (
                      <span key={event} className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] text-blue-600">
                        {event}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <Switch
                    checked={isEnabled}
                    onCheckedChange={() => toggleChannel(channel.id)}
                  />
                  <button className="rounded p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Notification Template */}
      <div className="rounded-lg border border-slate-200 bg-white p-5 mb-6">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">通知模板</h3>
        <p className="text-xs text-slate-500 mb-3">自定义通知内容模板，支持变量占位符</p>
        <div className="rounded-md border border-slate-200 bg-slate-50 p-4">
          <pre className="text-xs text-slate-600 whitespace-pre-wrap font-mono">
{`【APITest 执行通知】
项目: ${'${project_name}'}
套件: ${'${suite_name}'}
环境: ${'${env_name}'}
状态: ${'${run_status}'}
通过率: ${'${pass_rate}'}
耗时: ${'${duration}'}
失败用例:
${'${#each failed_cases}'}
  - ${'${this.name}'}: ${'${this.error}'}
${'${/each}'}
报告链接: ${'${report_url}'}`}
          </pre>
        </div>
        <div className="mt-3 flex justify-end">
          <Button variant="outline" size="sm">
            <TestTube className="mr-1.5 h-3.5 w-3.5" />
            发送测试通知
          </Button>
        </div>
      </div>

      {/* Jira Integration */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">缺陷管理集成</h3>
        <p className="text-xs text-slate-500 mb-3">失败用例一键创建缺陷工单</p>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="text-sm font-medium text-slate-700">Jira 地址</label>
            <Input placeholder="https://your-company.atlassian.net" className="mt-1.5" defaultValue="https://company.atlassian.net" />
          </div>
          <div>
            <label className="text-sm font-medium text-slate-700">默认项目</label>
            <Input placeholder="项目 Key" className="mt-1.5" defaultValue="BUG" />
          </div>
        </div>
        <div className="mt-3 flex justify-end gap-2">
          <Button variant="outline" size="sm">测试连接</Button>
          <Button size="sm">保存配置</Button>
        </div>
      </div>
    </div>
  );
}
