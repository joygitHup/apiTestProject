'use client';

import { useState } from 'react';
import { Plus, Search, Upload, Filter, ChevronRight, Code2 } from 'lucide-react';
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

type MethodType = 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH';

interface ApiItem {
  id: number;
  name: string;
  method: MethodType;
  path: string;
  group: string;
  tags: string[];
  status: 'active' | 'deprecated';
  updatedAt: string;
}

const methodColors: Record<MethodType, string> = {
  GET: 'bg-emerald-100 text-emerald-700',
  POST: 'bg-blue-100 text-blue-700',
  PUT: 'bg-amber-100 text-amber-700',
  DELETE: 'bg-red-100 text-red-700',
  PATCH: 'bg-purple-100 text-purple-700',
};

const apis: ApiItem[] = [
  { id: 1, name: '用户登录', method: 'POST', path: '/api/v1/auth/login', group: '认证模块', tags: ['鉴权', '核心'], status: 'active', updatedAt: '2024-12-17' },
  { id: 2, name: '获取用户信息', method: 'GET', path: '/api/v1/users/{id}', group: '用户模块', tags: ['核心'], status: 'active', updatedAt: '2024-12-17' },
  { id: 3, name: '创建订单', method: 'POST', path: '/api/v1/orders', group: '订单模块', tags: ['核心', '支付'], status: 'active', updatedAt: '2024-12-16' },
  { id: 4, name: '查询订单列表', method: 'GET', path: '/api/v1/orders', group: '订单模块', tags: ['查询'], status: 'active', updatedAt: '2024-12-16' },
  { id: 5, name: '取消订单', method: 'PUT', path: '/api/v1/orders/{id}/cancel', group: '订单模块', tags: ['核心'], status: 'active', updatedAt: '2024-12-15' },
  { id: 6, name: '商品搜索', method: 'GET', path: '/api/v1/products/search', group: '商品模块', tags: ['搜索'], status: 'active', updatedAt: '2024-12-15' },
  { id: 7, name: '获取商品详情', method: 'GET', path: '/api/v1/products/{id}', group: '商品模块', tags: ['查询'], status: 'active', updatedAt: '2024-12-14' },
  { id: 8, name: '发起支付', method: 'POST', path: '/api/v1/payments', group: '支付模块', tags: ['核心', '支付'], status: 'active', updatedAt: '2024-12-14' },
  { id: 9, name: '查询支付状态', method: 'GET', path: '/api/v1/payments/{id}/status', group: '支付模块', tags: ['支付'], status: 'active', updatedAt: '2024-12-13' },
  { id: 10, name: '退款申请', method: 'POST', path: '/api/v1/refunds', group: '支付模块', tags: ['支付'], status: 'deprecated', updatedAt: '2024-12-10' },
  { id: 11, name: '物流查询', method: 'GET', path: '/api/v1/logistics/{trackingNo}', group: '物流模块', tags: ['查询'], status: 'active', updatedAt: '2024-12-12' },
  { id: 12, name: '更新收货地址', method: 'PATCH', path: '/api/v1/users/{id}/address', group: '用户模块', tags: ['用户'], status: 'active', updatedAt: '2024-12-11' },
];

const groups = ['全部', '认证模块', '用户模块', '订单模块', '商品模块', '支付模块', '物流模块'];

export default function ApisPage() {
  const [search, setSearch] = useState('');
  const [selectedGroup, setSelectedGroup] = useState('全部');
  const [methodFilter, setMethodFilter] = useState<string>('ALL');

  const filtered = apis.filter((api) => {
    const matchSearch = api.name.includes(search) || api.path.includes(search);
    const matchGroup = selectedGroup === '全部' || api.group === selectedGroup;
    const matchMethod = methodFilter === 'ALL' || api.method === methodFilter;
    return matchSearch && matchGroup && matchMethod;
  });

  return (
    <div>
      <PageHeader
        title="接口管理"
        description="管理接口定义，支持 Swagger 导入与请求封装配置"
        actions={
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm">
              <Upload className="mr-1.5 h-3.5 w-3.5" />
              导入 Swagger
            </Button>
            <Dialog>
              <DialogTrigger asChild>
                <Button size="sm">
                  <Plus className="mr-1.5 h-3.5 w-3.5" />
                  新建接口
                </Button>
              </DialogTrigger>
              <DialogContent className="max-w-2xl">
                <DialogHeader>
                  <DialogTitle>新建接口定义</DialogTitle>
                </DialogHeader>
                <div className="space-y-4 pt-2">
                  <div className="grid grid-cols-3 gap-4">
                    <div className="col-span-2">
                      <label className="text-sm font-medium text-slate-700">接口名称</label>
                      <Input placeholder="如: 用户登录" className="mt-1.5" />
                    </div>
                    <div>
                      <label className="text-sm font-medium text-slate-700">请求方法</label>
                      <div className="mt-1.5 flex gap-1">
                        {(['GET', 'POST', 'PUT', 'DELETE'] as MethodType[]).map((m) => (
                          <button
                            key={m}
                            className={`rounded px-2 py-1.5 text-xs font-medium ${methodColors[m]} opacity-60 hover:opacity-100`}
                          >
                            {m}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">请求路径</label>
                    <Input placeholder="/api/v1/..." className="mt-1.5 font-mono" />
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="text-sm font-medium text-slate-700">所属分组</label>
                      <Input placeholder="如: 用户模块" className="mt-1.5" />
                    </div>
                    <div>
                      <label className="text-sm font-medium text-slate-700">鉴权方式</label>
                      <Input placeholder="Bearer Token" className="mt-1.5" />
                    </div>
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">标签</label>
                    <Input placeholder="多个标签用逗号分隔" className="mt-1.5" />
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">前置脚本 (Python)</label>
                    <div className="mt-1.5 rounded-md border border-slate-200 bg-slate-50 p-3">
                      <code className="text-xs text-slate-500"># 在此编写前置脚本，如签名计算、参数加密等</code>
                    </div>
                  </div>
                  <div className="flex justify-end gap-2 pt-2">
                    <Button variant="outline" size="sm">取消</Button>
                    <Button size="sm">创建</Button>
                  </div>
                </div>
              </DialogContent>
            </Dialog>
          </div>
        }
      />

      {/* Filters */}
      <div className="mb-4 flex items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <div className="relative w-64">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              placeholder="搜索接口名称或路径..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          <div className="flex items-center gap-1 rounded-md border border-slate-200 p-0.5">
            {['ALL', 'GET', 'POST', 'PUT', 'DELETE'].map((m) => (
              <button
                key={m}
                onClick={() => setMethodFilter(m)}
                className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                  methodFilter === m
                    ? 'bg-blue-600 text-white'
                    : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                {m === 'ALL' ? '全部' : m}
              </button>
            ))}
          </div>
        </div>
        <span className="text-xs text-slate-500">共 {filtered.length} 个接口</span>
      </div>

      {/* Group Tabs & API List */}
      <div className="flex gap-4">
        {/* Group Sidebar */}
        <div className="w-40 shrink-0">
          <div className="rounded-lg border border-slate-200 bg-white p-2">
            {groups.map((group) => (
              <button
                key={group}
                onClick={() => setSelectedGroup(group)}
                className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-xs font-medium transition-colors ${
                  selectedGroup === group
                    ? 'bg-blue-50 text-blue-700'
                    : 'text-slate-600 hover:bg-slate-50'
                }`}
              >
                {group}
                <span className="text-slate-400">
                  {group === '全部' ? apis.length : apis.filter((a) => a.group === group).length}
                </span>
              </button>
            ))}
          </div>
        </div>

        {/* API Table */}
        <div className="flex-1 rounded-lg border border-slate-200 bg-white">
          <table className="w-full">
            <thead>
              <tr className="border-b border-slate-100">
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">方法</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">接口名称</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">路径</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">标签</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">状态</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">更新时间</th>
                <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((api) => (
                <tr key={api.id} className="border-b border-slate-50 hover:bg-slate-50/50 transition-colors">
                  <td className="px-4 py-2.5">
                    <span className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-bold ${methodColors[api.method]}`}>
                      {api.method}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-sm font-medium text-slate-700">{api.name}</td>
                  <td className="px-4 py-2.5">
                    <code className="font-mono text-xs text-slate-500">{api.path}</code>
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex gap-1">
                      {api.tags.map((tag) => (
                        <span key={tag} className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                          {tag}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="px-4 py-2.5">
                    {api.status === 'active' ? (
                      <StatusBadge variant="success">正常</StatusBadge>
                    ) : (
                      <StatusBadge variant="warning">已废弃</StatusBadge>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-500">{api.updatedAt}</td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center justify-end gap-1">
                      <button className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600">
                        <Code2 className="h-3.5 w-3.5" />
                      </button>
                      <button className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600">
                        <ChevronRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
