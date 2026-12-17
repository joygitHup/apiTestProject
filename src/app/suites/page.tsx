'use client';

import { useState } from 'react';
import { Plus, Search, Play, Clock, Layers, Settings2 } from 'lucide-react';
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

interface Suite {
  id: number;
  name: string;
  description: string;
  caseCount: number;
  env: string;
  schedule: string;
  lastRun: string;
  lastStatus: 'passed' | 'failed' | 'never';
  passRate: string;
  tags: string[];
}

const suites: Suite[] = [
  { id: 1, name: '冒烟测试套件', description: '核心链路冒烟验证，每次发版前执行', caseCount: 28, env: 'test', schedule: '每日 08:00', lastRun: '10分钟前', lastStatus: 'passed', passRate: '100%', tags: ['冒烟', '核心'] },
  { id: 2, name: '订单回归测试', description: '订单模块全量回归，含正向与异常流程', caseCount: 65, env: 'staging', schedule: '每日 02:00', lastRun: '25分钟前', lastStatus: 'failed', passRate: '92.1%', tags: ['回归', '订单'] },
  { id: 3, name: '支付全量测试', description: '所有支付渠道接口全量验证', caseCount: 42, env: 'test', schedule: '每周一 06:00', lastRun: '1小时前', lastStatus: 'passed', passRate: '97.8%', tags: ['支付', '全量'] },
  { id: 4, name: '用户模块回归', description: '用户注册、登录、权限相关接口回归', caseCount: 38, env: 'test', schedule: '每日 10:00', lastRun: '3小时前', lastStatus: 'passed', passRate: '100%', tags: ['回归', '用户'] },
  { id: 5, name: '全量回归测试', description: '全项目所有接口全量回归', caseCount: 186, env: 'test', schedule: '每周日 00:00', lastRun: '3小时前', lastStatus: 'failed', passRate: '87.3%', tags: ['全量', '回归'] },
  { id: 6, name: '商品搜索专项', description: '商品搜索接口性能与准确性验证', caseCount: 24, env: 'staging', schedule: '-', lastRun: '2天前', lastStatus: 'passed', passRate: '96.7%', tags: ['搜索', '性能'] },
];

export default function SuitesPage() {
  const [search, setSearch] = useState('');

  const filtered = suites.filter(
    (s) => s.name.includes(search) || s.description.includes(search)
  );

  return (
    <div>
      <PageHeader
        title="测试套件"
        description="组装用例集合用于批量执行与回归测试"
        actions={
          <Dialog>
            <DialogTrigger asChild>
              <Button size="sm">
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                新建套件
              </Button>
            </DialogTrigger>
            <DialogContent className="max-w-2xl">
              <DialogHeader>
                <DialogTitle>新建测试套件</DialogTitle>
              </DialogHeader>
              <div className="space-y-4 pt-2">
                <div>
                  <label className="text-sm font-medium text-slate-700">套件名称</label>
                  <Input placeholder="如: 冒烟测试套件" className="mt-1.5" />
                </div>
                <div>
                  <label className="text-sm font-medium text-slate-700">描述</label>
                  <Input placeholder="套件描述" className="mt-1.5" />
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="text-sm font-medium text-slate-700">执行环境</label>
                    <select className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm">
                      <option>test - 测试环境</option>
                      <option>staging - 预发布环境</option>
                      <option>prod - 生产环境</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">定时策略</label>
                    <Input placeholder="Cron 表达式 或 选择预设" className="mt-1.5" />
                  </div>
                </div>
                <div>
                  <label className="text-sm font-medium text-slate-700">执行策略</label>
                  <div className="mt-1.5 grid grid-cols-3 gap-2">
                    <label className="flex items-center gap-2 rounded border border-slate-200 p-2.5 text-xs cursor-pointer hover:border-blue-300">
                      <input type="checkbox" className="rounded" />
                      失败重跑 (3次)
                    </label>
                    <label className="flex items-center gap-2 rounded border border-slate-200 p-2.5 text-xs cursor-pointer hover:border-blue-300">
                      <input type="checkbox" className="rounded" />
                      并行执行
                    </label>
                    <label className="flex items-center gap-2 rounded border border-slate-200 p-2.5 text-xs cursor-pointer hover:border-blue-300">
                      <input type="checkbox" className="rounded" />
                      失败即停
                    </label>
                  </div>
                </div>
                <div>
                  <label className="text-sm font-medium text-slate-700">包含用例</label>
                  <div className="mt-1.5 rounded-md border border-slate-200 p-3 max-h-32 overflow-y-auto">
                    <p className="text-xs text-slate-400">从用例列表中选择...</p>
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

      {/* Search */}
      <div className="mb-4 flex items-center justify-between">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索套件..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
        <span className="text-xs text-slate-500">共 {filtered.length} 个套件</span>
      </div>

      {/* Suite Cards */}
      <div className="grid grid-cols-2 gap-4">
        {filtered.map((suite) => (
          <div
            key={suite.id}
            className="rounded-lg border border-slate-200 bg-white p-5 transition-all hover:border-blue-200 hover:shadow-sm"
          >
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-50">
                  <Layers className="h-4.5 w-4.5 text-indigo-600" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">{suite.name}</h3>
                  <p className="text-xs text-slate-500 mt-0.5">{suite.description}</p>
                </div>
              </div>
              {suite.lastStatus === 'passed' && <StatusBadge variant="success">通过</StatusBadge>}
              {suite.lastStatus === 'failed' && <StatusBadge variant="error">失败</StatusBadge>}
              {suite.lastStatus === 'never' && <StatusBadge variant="default">未执行</StatusBadge>}
            </div>

            <div className="mt-4 grid grid-cols-4 gap-3">
              <div>
                <p className="text-[11px] text-slate-400">用例数</p>
                <p className="text-sm font-semibold text-slate-700">{suite.caseCount}</p>
              </div>
              <div>
                <p className="text-[11px] text-slate-400">环境</p>
                <p className="text-sm font-semibold text-slate-700">{suite.env}</p>
              </div>
              <div>
                <p className="text-[11px] text-slate-400">通过率</p>
                <p className="text-sm font-semibold text-slate-700">{suite.passRate}</p>
              </div>
              <div>
                <p className="text-[11px] text-slate-400">定时</p>
                <p className="text-sm font-medium text-slate-600">{suite.schedule}</p>
              </div>
            </div>

            <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3">
              <div className="flex items-center gap-1">
                {suite.tags.map((tag) => (
                  <span key={tag} className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                    {tag}
                  </span>
                ))}
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-[11px] text-slate-400">
                  <Clock className="mr-0.5 inline h-3 w-3" />
                  {suite.lastRun}
                </span>
                <button className="rounded p-1 text-emerald-500 hover:bg-emerald-50">
                  <Play className="h-4 w-4" />
                </button>
                <button className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600">
                  <Settings2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
