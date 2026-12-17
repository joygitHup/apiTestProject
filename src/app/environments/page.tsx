'use client';

import { useState } from 'react';
import { Plus, Search, Copy, Trash2, Eye, EyeOff, RefreshCw } from 'lucide-react';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';

const environments = [
  {
    id: 1,
    name: 'test',
    label: '测试环境',
    baseUrl: 'https://test-api.example.com',
    timeout: 30,
    status: 'active',
    auth: 'Bearer Token',
    updatedAt: '2024-12-17 10:30',
    variables: 12,
  },
  {
    id: 2,
    name: 'staging',
    label: '预发布环境',
    baseUrl: 'https://staging-api.example.com',
    timeout: 30,
    status: 'active',
    auth: 'OAuth 2.0',
    updatedAt: '2024-12-16 15:20',
    variables: 10,
  },
  {
    id: 3,
    name: 'prod',
    label: '生产环境',
    baseUrl: 'https://api.example.com',
    timeout: 15,
    status: 'active',
    auth: 'API Key',
    updatedAt: '2024-12-15 09:00',
    variables: 8,
  },
  {
    id: 4,
    name: 'dev',
    label: '开发环境',
    baseUrl: 'https://dev-api.example.com',
    timeout: 60,
    status: 'inactive',
    auth: 'None',
    updatedAt: '2024-12-10 14:00',
    variables: 15,
  },
];

const envVariables = [
  { key: 'BASE_URL', value: 'https://test-api.example.com', encrypted: false, scope: '全局' },
  { key: 'AUTH_TOKEN', value: '••••••••••••••••', encrypted: true, scope: '全局' },
  { key: 'DB_HOST', value: 'test-db.internal.example.com', encrypted: false, scope: '数据库' },
  { key: 'DB_PASSWORD', value: '••••••••••', encrypted: true, scope: '数据库' },
  { key: 'REDIS_URL', value: 'redis://test-redis:6379', encrypted: false, scope: '缓存' },
  { key: 'SIGN_SECRET', value: '••••••••••••••', encrypted: true, scope: '签名' },
  { key: 'TIMEOUT_MS', value: '30000', encrypted: false, scope: '全局' },
  { key: 'RETRY_COUNT', value: '3', encrypted: false, scope: '全局' },
];

export default function EnvironmentsPage() {
  const [search, setSearch] = useState('');
  const [showSecrets, setShowSecrets] = useState<Record<number, boolean>>({});

  const toggleSecret = (index: number) => {
    setShowSecrets((prev) => ({ ...prev, [index]: !prev[index] }));
  };

  return (
    <div>
      <PageHeader
        title="环境配置"
        description="管理多环境配置、全局变量与密钥"
        actions={
          <Dialog>
            <DialogTrigger asChild>
              <Button size="sm">
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                新建环境
              </Button>
            </DialogTrigger>
            <DialogContent className="max-w-lg">
              <DialogHeader>
                <DialogTitle>新建环境</DialogTitle>
              </DialogHeader>
              <div className="space-y-4 pt-2">
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="text-sm font-medium text-slate-700">环境名称</label>
                    <Input placeholder="如: test, staging" className="mt-1.5" />
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">显示名称</label>
                    <Input placeholder="如: 测试环境" className="mt-1.5" />
                  </div>
                </div>
                <div>
                  <label className="text-sm font-medium text-slate-700">Base URL</label>
                  <Input placeholder="https://api.example.com" className="mt-1.5" />
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="text-sm font-medium text-slate-700">超时时间(秒)</label>
                    <Input type="number" placeholder="30" className="mt-1.5" />
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">鉴权方式</label>
                    <Input placeholder="Bearer Token" className="mt-1.5" />
                  </div>
                </div>
                <div className="flex justify-end gap-2 pt-2">
                  <Button variant="outline" size="sm">取消</Button>
                  <Button size="sm">创建</Button>
                </div>
              </div>
            </DialogContent>
          </Dialog>
        }
      />

      {/* Environment Cards */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        {environments.map((env) => (
          <div
            key={env.id}
            className="rounded-lg border border-slate-200 bg-white p-4 transition-all hover:border-blue-200 hover:shadow-sm"
          >
            <div className="flex items-center justify-between">
              <span className="font-mono text-sm font-semibold text-slate-900">{env.name}</span>
              {env.status === 'active' ? (
                <StatusBadge variant="success">启用</StatusBadge>
              ) : (
                <StatusBadge variant="default">禁用</StatusBadge>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-500">{env.label}</p>
            <p className="mt-2 font-mono text-[11px] text-slate-400 truncate">{env.baseUrl}</p>
            <div className="mt-3 flex items-center justify-between text-[11px] text-slate-400">
              <span>鉴权: {env.auth}</span>
              <span>{env.variables} 变量</span>
            </div>
          </div>
        ))}
      </div>

      {/* Variables Table */}
      <div className="rounded-lg border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">环境变量</h3>
            <p className="text-xs text-slate-500 mt-0.5">当前项目的全局变量与密钥配置</p>
          </div>
          <div className="flex items-center gap-2">
            <div className="relative w-56">
              <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <Input
                placeholder="搜索变量..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="h-8 pl-9 text-xs"
              />
            </div>
            <Button variant="outline" size="sm" className="h-8">
              <Plus className="mr-1 h-3 w-3" />
              添加变量
            </Button>
          </div>
        </div>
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
            {envVariables
              .filter((v) => v.key.toLowerCase().includes(search.toLowerCase()))
              .map((variable, index) => (
                <tr key={variable.key} className="border-b border-slate-50 hover:bg-slate-50/50">
                  <td className="px-5 py-2.5">
                    <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-700">
                      {variable.key}
                    </code>
                  </td>
                  <td className="px-5 py-2.5">
                    <span className="font-mono text-xs text-slate-600">
                      {showSecrets[index] ? variable.value.replace(/•/g, 'x') : variable.value}
                    </span>
                  </td>
                  <td className="px-5 py-2.5">
                    <span className="text-xs text-slate-500">{variable.scope}</span>
                  </td>
                  <td className="px-5 py-2.5">
                    {variable.encrypted ? (
                      <StatusBadge variant="warning">加密</StatusBadge>
                    ) : (
                      <StatusBadge variant="default">明文</StatusBadge>
                    )}
                  </td>
                  <td className="px-5 py-2.5">
                    <div className="flex items-center justify-end gap-1">
                      <button
                        onClick={() => toggleSecret(index)}
                        className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                      >
                        {showSecrets[index] ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                      </button>
                      <button className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600">
                        <Copy className="h-3.5 w-3.5" />
                      </button>
                      <button className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
