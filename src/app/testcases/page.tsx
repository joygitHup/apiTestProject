'use client';

import { useState, Fragment } from 'react';
import { Plus, Search, Play, Copy, Trash2, GripVertical, ChevronDown, ChevronRight, Code2 } from 'lucide-react';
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

interface TestCase {
  id: number;
  name: string;
  module: string;
  steps: number;
  priority: 'P0' | 'P1' | 'P2' | 'P3';
  status: 'active' | 'disabled';
  lastRun: string;
  passRate: string;
  tags: string[];
  dataDriven: boolean;
}

const testCases: TestCase[] = [
  { id: 1, name: '用户登录-正常流程', module: '认证模块', steps: 3, priority: 'P0', status: 'active', lastRun: '10分钟前', passRate: '100%', tags: ['冒烟'], dataDriven: false },
  { id: 2, name: '用户登录-密码错误', module: '认证模块', steps: 2, priority: 'P1', status: 'active', lastRun: '10分钟前', passRate: '100%', tags: ['异常'], dataDriven: true },
  { id: 3, name: '创建订单-完整流程', module: '订单模块', steps: 5, priority: 'P0', status: 'active', lastRun: '25分钟前', passRate: '98.5%', tags: ['核心', '冒烟'], dataDriven: true },
  { id: 4, name: '订单取消-退款验证', module: '订单模块', steps: 4, priority: 'P1', status: 'active', lastRun: '25分钟前', passRate: '95.2%', tags: ['核心'], dataDriven: false },
  { id: 5, name: '商品搜索-关键词匹配', module: '商品模块', steps: 2, priority: 'P1', status: 'active', lastRun: '2小时前', passRate: '100%', tags: ['搜索'], dataDriven: true },
  { id: 6, name: '支付-微信支付渠道', module: '支付模块', steps: 4, priority: 'P0', status: 'active', lastRun: '1小时前', passRate: '97.8%', tags: ['核心', '支付'], dataDriven: false },
  { id: 7, name: '支付-支付宝渠道', module: '支付模块', steps: 4, priority: 'P0', status: 'active', lastRun: '1小时前', passRate: '96.5%', tags: ['核心', '支付'], dataDriven: false },
  { id: 8, name: '物流状态-轮询查询', module: '物流模块', steps: 3, priority: 'P2', status: 'disabled', lastRun: '3天前', passRate: '89.0%', tags: ['物流'], dataDriven: false },
  { id: 9, name: '用户信息-修改头像', module: '用户模块', steps: 3, priority: 'P2', status: 'active', lastRun: '1天前', passRate: '100%', tags: ['用户'], dataDriven: false },
  { id: 10, name: '订单列表-分页查询', module: '订单模块', steps: 2, priority: 'P1', status: 'active', lastRun: '25分钟前', passRate: '100%', tags: ['查询'], dataDriven: true },
];

const priorityColors = {
  P0: 'bg-red-100 text-red-700',
  P1: 'bg-amber-100 text-amber-700',
  P2: 'bg-blue-100 text-blue-700',
  P3: 'bg-slate-100 text-slate-600',
};

export default function TestCasesPage() {
  const [search, setSearch] = useState('');
  const [expandedCase, setExpandedCase] = useState<number | null>(null);

  const filtered = testCases.filter(
    (tc) => tc.name.includes(search) || tc.module.includes(search)
  );

  return (
    <div>
      <PageHeader
        title="用例编排"
        description="步骤式编排测试用例，支持变量传递、断言配置与数据驱动"
        actions={
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm">
              <Code2 className="mr-1.5 h-3.5 w-3.5" />
              代码模式
            </Button>
            <Dialog>
              <DialogTrigger asChild>
                <Button size="sm">
                  <Plus className="mr-1.5 h-3.5 w-3.5" />
                  新建用例
                </Button>
              </DialogTrigger>
              <DialogContent className="max-w-3xl">
                <DialogHeader>
                  <DialogTitle>新建测试用例</DialogTitle>
                </DialogHeader>
                <div className="space-y-4 pt-2">
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="text-sm font-medium text-slate-700">用例名称</label>
                      <Input placeholder="如: 用户登录-正常流程" className="mt-1.5" />
                    </div>
                    <div>
                      <label className="text-sm font-medium text-slate-700">所属模块</label>
                      <Input placeholder="如: 认证模块" className="mt-1.5" />
                    </div>
                  </div>

                  {/* Steps */}
                  <div>
                    <div className="flex items-center justify-between mb-2">
                      <label className="text-sm font-medium text-slate-700">测试步骤</label>
                      <Button variant="outline" size="sm" className="h-7 text-xs">
                        <Plus className="mr-1 h-3 w-3" />
                        添加步骤
                      </Button>
                    </div>
                    <div className="space-y-2">
                      {[1, 2, 3].map((step) => (
                        <div key={step} className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 p-3">
                          <GripVertical className="h-4 w-4 text-slate-300" />
                          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-100 text-xs font-medium text-blue-700">
                            {step}
                          </span>
                          <div className="flex-1 grid grid-cols-4 gap-2">
                            <select className="rounded border border-slate-200 bg-white px-2 py-1 text-xs">
                              <option>POST</option>
                              <option>GET</option>
                              <option>PUT</option>
                              <option>DELETE</option>
                            </select>
                            <Input placeholder="选择接口" className="h-7 text-xs col-span-2" />
                            <Input placeholder="数据集(可选)" className="h-7 text-xs" />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Assertions */}
                  <div>
                    <label className="text-sm font-medium text-slate-700">断言配置</label>
                    <div className="mt-1.5 space-y-2">
                      <div className="flex items-center gap-2 rounded border border-slate-200 bg-white p-2">
                        <span className="text-xs text-slate-500">状态码</span>
                        <span className="text-xs font-medium">== 200</span>
                      </div>
                      <div className="flex items-center gap-2 rounded border border-slate-200 bg-white p-2">
                        <span className="text-xs text-slate-500">JSONPath</span>
                        <span className="font-mono text-xs">$.code == 0</span>
                      </div>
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

      {/* Search & Filter */}
      <div className="mb-4 flex items-center justify-between">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索用例名称或模块..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
        <span className="text-xs text-slate-500">共 {filtered.length} 个用例</span>
      </div>

      {/* Test Case List */}
      <div className="rounded-lg border border-slate-200 bg-white">
        <table className="w-full">
          <thead>
            <tr className="border-b border-slate-100">
              <th className="w-8 px-3 py-2.5" />
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">用例名称</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">模块</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">步骤</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">优先级</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">标签</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">数据驱动</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">通过率</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">最近执行</th>
              <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((tc) => (
              <Fragment key={tc.id}>
                <tr className="border-b border-slate-50 hover:bg-slate-50/50 transition-colors">
                  <td className="px-3 py-2.5">
                    <button
                      onClick={() => setExpandedCase(expandedCase === tc.id ? null : tc.id)}
                      className="rounded p-0.5 text-slate-400 hover:text-slate-600"
                    >
                      {expandedCase === tc.id ? (
                        <ChevronDown className="h-4 w-4" />
                      ) : (
                        <ChevronRight className="h-4 w-4" />
                      )}
                    </button>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="text-sm font-medium text-slate-700">{tc.name}</span>
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-500">{tc.module}</td>
                  <td className="px-4 py-2.5">
                    <span className="text-xs text-slate-600">{tc.steps} 步</span>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${priorityColors[tc.priority]}`}>
                      {tc.priority}
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex gap-1">
                      {tc.tags.map((tag) => (
                        <span key={tag} className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                          {tag}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="px-4 py-2.5">
                    {tc.dataDriven ? (
                      <StatusBadge variant="info">参数化</StatusBadge>
                    ) : (
                      <span className="text-xs text-slate-400">-</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="text-sm font-medium text-slate-700">{tc.passRate}</span>
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-500">{tc.lastRun}</td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center justify-end gap-1">
                      <button className="rounded p-1 text-emerald-500 hover:bg-emerald-50">
                        <Play className="h-3.5 w-3.5" />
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
                {expandedCase === tc.id && (
                  <tr key={`${tc.id}-detail`} className="bg-slate-50/50">
                    <td colSpan={10} className="px-6 py-4">
                      <div className="text-xs text-slate-500 mb-2 font-medium">步骤详情</div>
                      <div className="space-y-2">
                        {Array.from({ length: tc.steps }).map((_, i) => (
                          <div key={i} className="flex items-center gap-3 rounded border border-slate-200 bg-white p-2.5">
                            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-blue-100 text-[10px] font-medium text-blue-700">
                              {i + 1}
                            </span>
                            <span className="font-mono text-xs text-slate-500">
                              Step {i + 1}: 调用接口 → 提取变量 → 执行断言
                            </span>
                          </div>
                        ))}
                      </div>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
