'use client';

import { useState } from 'react';
import { Plus, MoreHorizontal, Search, Users, Globe, Clock } from 'lucide-react';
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

const projects = [
  { id: 1, name: '电商交易系统', desc: '核心交易链路接口测试', apis: 68, cases: 423, members: 8, env: 3, updatedAt: '2 小时前', status: 'active' },
  { id: 2, name: '用户中心服务', desc: '用户注册、登录、权限相关接口', apis: 32, cases: 187, members: 5, env: 3, updatedAt: '1 天前', status: 'active' },
  { id: 3, name: '支付网关', desc: '第三方支付渠道对接测试', apis: 24, cases: 156, members: 4, env: 2, updatedAt: '3 天前', status: 'active' },
  { id: 4, name: '物流追踪系统', desc: '物流状态查询与推送接口', apis: 18, cases: 94, members: 3, env: 2, updatedAt: '1 周前', status: 'archived' },
  { id: 5, name: '营销活动平台', desc: '优惠券、促销活动相关接口', apis: 44, cases: 287, members: 6, env: 3, updatedAt: '5 天前', status: 'active' },
  { id: 6, name: '数据分析服务', desc: '报表与数据聚合接口', apis: 15, cases: 62, members: 3, env: 2, updatedAt: '2 周前', status: 'archived' },
];

export default function ProjectsPage() {
  const [search, setSearch] = useState('');

  const filtered = projects.filter((p) =>
    p.name.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div>
      <PageHeader
        title="项目管理"
        description="管理测试项目，项目间接口、用例、数据隔离"
        actions={
          <Dialog>
            <DialogTrigger asChild>
              <Button size="sm">
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                新建项目
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>新建项目</DialogTitle>
              </DialogHeader>
              <div className="space-y-4 pt-2">
                <div>
                  <label className="text-sm font-medium text-slate-700">项目名称</label>
                  <Input placeholder="输入项目名称" className="mt-1.5" />
                </div>
                <div>
                  <label className="text-sm font-medium text-slate-700">项目描述</label>
                  <Input placeholder="输入项目描述" className="mt-1.5" />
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

      {/* Search */}
      <div className="mb-4">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索项目..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
      </div>

      {/* Project Grid */}
      <div className="grid grid-cols-3 gap-4">
        {filtered.map((project) => (
          <div
            key={project.id}
            className="group rounded-lg border border-slate-200 bg-white p-5 transition-all hover:border-blue-200 hover:shadow-sm"
          >
            <div className="flex items-start justify-between">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50">
                <Globe className="h-5 w-5 text-blue-600" />
              </div>
              <div className="flex items-center gap-1">
                {project.status === 'active' ? (
                  <StatusBadge variant="success">活跃</StatusBadge>
                ) : (
                  <StatusBadge variant="default">已归档</StatusBadge>
                )}
                <button className="ml-1 rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600">
                  <MoreHorizontal className="h-4 w-4" />
                </button>
              </div>
            </div>
            <h3 className="mt-3 text-sm font-semibold text-slate-900">{project.name}</h3>
            <p className="mt-1 text-xs text-slate-500 line-clamp-2">{project.desc}</p>

            <div className="mt-4 flex items-center gap-4 text-xs text-slate-500">
              <span className="flex items-center gap-1">
                <Globe className="h-3 w-3" />
                {project.apis} 接口
              </span>
              <span className="flex items-center gap-1">
                <Clock className="h-3 w-3" />
                {project.cases} 用例
              </span>
              <span className="flex items-center gap-1">
                <Users className="h-3 w-3" />
                {project.members} 成员
              </span>
            </div>

            <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3">
              <span className="text-[11px] text-slate-400">更新于 {project.updatedAt}</span>
              <span className="text-[11px] text-slate-400">{project.env} 个环境</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
