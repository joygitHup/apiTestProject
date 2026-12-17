'use client';

import { useState } from 'react';
import { Save, Users, Shield, Key, Database, RefreshCw } from 'lucide-react';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';

const members = [
  { id: 1, name: '张三', email: 'zhangsan@company.com', role: '管理员', lastActive: '在线', avatar: '张' },
  { id: 2, name: '李四', email: 'lisi@company.com', role: '测试开发', lastActive: '5分钟前', avatar: '李' },
  { id: 3, name: '王五', email: 'wangwu@company.com', role: '测试工程师', lastActive: '1小时前', avatar: '王' },
  { id: 4, name: '赵六', email: 'zhaoliu@company.com', role: '测试工程师', lastActive: '3小时前', avatar: '赵' },
  { id: 5, name: '孙七', email: 'sunqi@company.com', role: '只读', lastActive: '1天前', avatar: '孙' },
];

const roleColors: Record<string, string> = {
  '管理员': 'bg-red-50 text-red-700 border-red-200',
  '测试开发': 'bg-blue-50 text-blue-700 border-blue-200',
  '测试工程师': 'bg-emerald-50 text-emerald-700 border-emerald-200',
  '只读': 'bg-slate-100 text-slate-600 border-slate-200',
};

const auditLogs = [
  { time: '2024-12-17 10:30:15', user: '张三', action: '创建用例', target: '用户登录-正常流程', ip: '192.168.1.100' },
  { time: '2024-12-17 10:28:42', user: '李四', action: '修改接口', target: 'POST /api/v1/orders', ip: '192.168.1.101' },
  { time: '2024-12-17 10:15:30', user: '张三', action: '执行套件', target: '订单回归测试', ip: '192.168.1.100' },
  { time: '2024-12-17 09:50:18', user: '王五', action: '修改环境', target: 'staging 配置', ip: '192.168.1.102' },
  { time: '2024-12-17 09:30:00', user: '系统', action: '定时执行', target: '冒烟测试套件', ip: '-' },
  { time: '2024-12-17 09:15:22', user: '李四', action: '导入接口', target: 'Swagger - 商品模块', ip: '192.168.1.101' },
  { time: '2024-12-16 18:00:00', user: '系统', action: '定时执行', target: '全量回归测试', ip: '-' },
  { time: '2024-12-16 17:30:45', user: '赵六', action: '删除数据集', target: '旧版登录数据', ip: '192.168.1.103' },
];

export default function SettingsPage() {
  return (
    <div>
      <PageHeader
        title="系统设置"
        description="管理平台配置、用户权限与审计日志"
      />

      <Tabs defaultValue="general">
        <TabsList className="mb-6">
          <TabsTrigger value="general">通用设置</TabsTrigger>
          <TabsTrigger value="members">成员管理</TabsTrigger>
          <TabsTrigger value="audit">审计日志</TabsTrigger>
        </TabsList>

        {/* General Settings */}
        <TabsContent value="general">
          <div className="space-y-6">
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900 mb-4">执行配置</h3>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-sm font-medium text-slate-700">默认超时时间(秒)</label>
                  <Input className="mt-1.5" defaultValue="30" />
                </div>
                <div>
                  <label className="text-sm font-medium text-slate-700">默认重试次数</label>
                  <Input className="mt-1.5" defaultValue="3" />
                </div>
                <div>
                  <label className="text-sm font-medium text-slate-700">并行执行数</label>
                  <Input className="mt-1.5" defaultValue="4" />
                </div>
                <div>
                  <label className="text-sm font-medium text-slate-700">报告保留天数</label>
                  <Input className="mt-1.5" defaultValue="90" />
                </div>
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900 mb-4">安全设置</h3>
              <div className="space-y-4">
                <div className="flex items-center justify-between rounded-md border border-slate-200 p-3">
                  <div className="flex items-center gap-3">
                    <Key className="h-4 w-4 text-slate-400" />
                    <div>
                      <p className="text-sm font-medium text-slate-700">密钥加密存储</p>
                      <p className="text-xs text-slate-500">所有环境变量中的密钥使用 AES-256 加密</p>
                    </div>
                  </div>
                  <StatusBadge variant="success">已启用</StatusBadge>
                </div>
                <div className="flex items-center justify-between rounded-md border border-slate-200 p-3">
                  <div className="flex items-center gap-3">
                    <Shield className="h-4 w-4 text-slate-400" />
                    <div>
                      <p className="text-sm font-medium text-slate-700">操作审计</p>
                      <p className="text-xs text-slate-500">记录所有用户操作日志</p>
                    </div>
                  </div>
                  <StatusBadge variant="success">已启用</StatusBadge>
                </div>
                <div className="flex items-center justify-between rounded-md border border-slate-200 p-3">
                  <div className="flex items-center gap-3">
                    <Database className="h-4 w-4 text-slate-400" />
                    <div>
                      <p className="text-sm font-medium text-slate-700">数据备份</p>
                      <p className="text-xs text-slate-500">每日自动备份数据库</p>
                    </div>
                  </div>
                  <StatusBadge variant="success">已启用</StatusBadge>
                </div>
              </div>
            </div>

            <div className="flex justify-end">
              <Button size="sm">
                <Save className="mr-1.5 h-3.5 w-3.5" />
                保存设置
              </Button>
            </div>
          </div>
        </TabsContent>

        {/* Members */}
        <TabsContent value="members">
          <div className="rounded-lg border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">项目成员</h3>
                <p className="text-xs text-slate-500 mt-0.5">管理项目成员与角色分配</p>
              </div>
              <Button size="sm">
                <Users className="mr-1.5 h-3.5 w-3.5" />
                邀请成员
              </Button>
            </div>
            <table className="w-full">
              <thead>
                <tr className="border-b border-slate-100">
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">成员</th>
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">邮箱</th>
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">角色</th>
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">最近活跃</th>
                  <th className="px-5 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
                </tr>
              </thead>
              <tbody>
                {members.map((member) => (
                  <tr key={member.id} className="border-b border-slate-50 hover:bg-slate-50/50">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-2.5">
                        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-blue-100 text-xs font-medium text-blue-700">
                          {member.avatar}
                        </div>
                        <span className="text-sm font-medium text-slate-700">{member.name}</span>
                      </div>
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-500">{member.email}</td>
                    <td className="px-5 py-3">
                      <span className={`rounded border px-2 py-0.5 text-[11px] font-medium ${roleColors[member.role]}`}>
                        {member.role}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-500">{member.lastActive}</td>
                    <td className="px-5 py-3">
                      <div className="flex justify-end">
                        <Button variant="ghost" size="sm" className="h-7 text-xs">编辑</Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </TabsContent>

        {/* Audit Logs */}
        <TabsContent value="audit">
          <div className="rounded-lg border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">操作审计日志</h3>
                <p className="text-xs text-slate-500 mt-0.5">记录所有用户操作，便于追溯与审计</p>
              </div>
            </div>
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
                {auditLogs.map((log, index) => (
                  <tr key={index} className="border-b border-slate-50 hover:bg-slate-50/50">
                    <td className="px-5 py-2.5 font-mono text-xs text-slate-500">{log.time}</td>
                    <td className="px-5 py-2.5 text-sm text-slate-700">{log.user}</td>
                    <td className="px-5 py-2.5">
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">{log.action}</span>
                    </td>
                    <td className="px-5 py-2.5 text-xs text-slate-600">{log.target}</td>
                    <td className="px-5 py-2.5 font-mono text-xs text-slate-400">{log.ip}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
