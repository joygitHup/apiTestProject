'use client';

import { useState, Fragment } from 'react';
import { Search, Download, Eye, RefreshCw, Filter, ChevronDown, ChevronRight, CheckCircle2, XCircle, AlertTriangle } from 'lucide-react';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

interface RunRecord {
  id: string;
  suite: string;
  env: string;
  trigger: 'manual' | 'cron' | 'ci';
  status: 'passed' | 'failed' | 'running' | 'cancelled';
  total: number;
  passed: number;
  failed: number;
  skipped: number;
  duration: string;
  startTime: string;
  rerun: boolean;
}

const runRecords: RunRecord[] = [
  { id: 'RUN-2847', suite: '订单回归测试', env: 'staging', trigger: 'cron', status: 'passed', total: 65, passed: 64, failed: 1, skipped: 0, duration: '3m 42s', startTime: '2024-12-17 10:30', rerun: false },
  { id: 'RUN-2846', suite: '支付接口全量', env: 'test', trigger: 'manual', status: 'failed', total: 42, passed: 39, failed: 3, skipped: 0, duration: '5m 18s', startTime: '2024-12-17 10:05', rerun: true },
  { id: 'RUN-2845', suite: '用户模块冒烟', env: 'test', trigger: 'ci', status: 'passed', total: 28, passed: 28, failed: 0, skipped: 0, duration: '1m 05s', startTime: '2024-12-17 09:30', rerun: false },
  { id: 'RUN-2844', suite: '商品搜索接口', env: 'staging', trigger: 'manual', status: 'passed', total: 24, passed: 23, failed: 1, skipped: 0, duration: '2m 33s', startTime: '2024-12-17 08:00', rerun: false },
  { id: 'RUN-2843', suite: '物流跟踪接口', env: 'prod', trigger: 'cron', status: 'running', total: 18, passed: 12, failed: 0, skipped: 6, duration: '-', startTime: '2024-12-17 11:00', rerun: false },
  { id: 'RUN-2842', suite: '全量回归测试', env: 'test', trigger: 'cron', status: 'failed', total: 186, passed: 162, failed: 18, skipped: 6, duration: '12m 07s', startTime: '2024-12-17 00:00', rerun: true },
  { id: 'RUN-2841', suite: '冒烟测试套件', env: 'test', trigger: 'cron', status: 'passed', total: 28, passed: 28, failed: 0, skipped: 0, duration: '1m 48s', startTime: '2024-12-16 08:00', rerun: false },
  { id: 'RUN-2840', suite: '支付全量测试', env: 'test', trigger: 'manual', status: 'cancelled', total: 42, passed: 20, failed: 2, skipped: 20, duration: '2m 15s', startTime: '2024-12-16 15:30', rerun: false },
];

const triggerLabels = { manual: '手动', cron: '定时', ci: 'CI' };
const triggerColors = { manual: 'bg-blue-50 text-blue-700 border-blue-200', cron: 'bg-purple-50 text-purple-700 border-purple-200', ci: 'bg-orange-50 text-orange-700 border-orange-200' };

const failedCases = [
  { name: '创建订单-库存不足场景', module: '订单模块', error: 'AssertionError: Expected status 200, got 500', type: 'code_defect' },
  { name: '支付回调-超时重试', module: '支付模块', error: 'TimeoutError: Request timed out after 30000ms', type: 'env_issue' },
  { name: '订单取消-并发冲突', module: '订单模块', error: 'AssertionError: $.data.status expected "cancelled", got "pending"', type: 'code_defect' },
];

const typeLabels: Record<string, { label: string; variant: 'error' | 'warning' | 'info' }> = {
  code_defect: { label: '代码缺陷', variant: 'error' },
  env_issue: { label: '环境问题', variant: 'warning' },
  data_issue: { label: '数据问题', variant: 'info' },
  api_change: { label: '接口变更', variant: 'warning' },
};

export default function RunsPage() {
  const [search, setSearch] = useState('');
  const [expandedRun, setExpandedRun] = useState<string | null>(null);

  const filtered = runRecords.filter(
    (r) => r.id.toLowerCase().includes(search.toLowerCase()) || r.suite.includes(search)
  );

  return (
    <div>
      <PageHeader
        title="执行报告"
        description="查看测试执行记录、Allure 报告与历史趋势"
        actions={
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm">
              <Download className="mr-1.5 h-3.5 w-3.5" />
              导出报告
            </Button>
          </div>
        }
      />

      {/* Summary Stats */}
      <div className="grid grid-cols-5 gap-3 mb-6">
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <p className="text-[11px] text-slate-400">总执行次数</p>
          <p className="text-xl font-bold text-slate-900 mt-1">2,847</p>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <p className="text-[11px] text-slate-400">今日执行</p>
          <p className="text-xl font-bold text-slate-900 mt-1">342</p>
        </div>
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4">
          <p className="text-[11px] text-emerald-600">通过</p>
          <p className="text-xl font-bold text-emerald-700 mt-1">2,618</p>
        </div>
        <div className="rounded-lg border border-red-200 bg-red-50 p-4">
          <p className="text-[11px] text-red-600">失败</p>
          <p className="text-xl font-bold text-red-700 mt-1">187</p>
        </div>
        <div className="rounded-lg border border-blue-200 bg-blue-50 p-4">
          <p className="text-[11px] text-blue-600">平均通过率</p>
          <p className="text-xl font-bold text-blue-700 mt-1">96.2%</p>
        </div>
      </div>

      {/* Search */}
      <div className="mb-4 flex items-center justify-between">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索执行ID或套件名..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" className="h-8 text-xs">
            <Filter className="mr-1 h-3 w-3" />
            筛选
          </Button>
        </div>
      </div>

      {/* Run Records */}
      <div className="rounded-lg border border-slate-200 bg-white">
        <table className="w-full">
          <thead>
            <tr className="border-b border-slate-100">
              <th className="w-8 px-3 py-2.5" />
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">执行ID</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">测试套件</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">环境</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">触发</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">状态</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">用例结果</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">耗时</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">开始时间</th>
              <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((run) => (
              <Fragment key={run.id}>
                <tr className="border-b border-slate-50 hover:bg-slate-50/50 transition-colors">
                  <td className="px-3 py-2.5">
                    <button
                      onClick={() => setExpandedRun(expandedRun === run.id ? null : run.id)}
                      className="rounded p-0.5 text-slate-400 hover:text-slate-600"
                    >
                      {expandedRun === run.id ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                    </button>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="font-mono text-xs font-medium text-blue-600">{run.id}</span>
                    {run.rerun && <span className="ml-1.5 text-[10px] text-amber-600">(重跑)</span>}
                  </td>
                  <td className="px-4 py-2.5 text-sm text-slate-700">{run.suite}</td>
                  <td className="px-4 py-2.5">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-600">{run.env}</span>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${triggerColors[run.trigger]}`}>
                      {triggerLabels[run.trigger]}
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    {run.status === 'passed' && <StatusBadge variant="success">通过</StatusBadge>}
                    {run.status === 'failed' && <StatusBadge variant="error">失败</StatusBadge>}
                    {run.status === 'running' && <StatusBadge variant="info">执行中</StatusBadge>}
                    {run.status === 'cancelled' && <StatusBadge variant="default">已取消</StatusBadge>}
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center gap-1.5 text-xs">
                      <span className="flex items-center gap-0.5 text-emerald-600">
                        <CheckCircle2 className="h-3 w-3" />{run.passed}
                      </span>
                      <span className="flex items-center gap-0.5 text-red-600">
                        <XCircle className="h-3 w-3" />{run.failed}
                      </span>
                      {run.skipped > 0 && (
                        <span className="flex items-center gap-0.5 text-slate-400">
                          -{run.skipped}
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-500">{run.duration}</td>
                  <td className="px-4 py-2.5 text-xs text-slate-500">{run.startTime}</td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center justify-end gap-1">
                      <button className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600">
                        <Eye className="h-3.5 w-3.5" />
                      </button>
                      {run.status === 'failed' && (
                        <button className="rounded p-1 text-amber-500 hover:bg-amber-50">
                          <RefreshCw className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
                {expandedRun === run.id && run.status === 'failed' && (
                  <tr key={`${run.id}-detail`} className="bg-red-50/30">
                    <td colSpan={10} className="px-6 py-4">
                      <div className="text-xs font-medium text-red-700 mb-3">失败用例分析</div>
                      <div className="space-y-2">
                        {failedCases.map((fc, i) => (
                          <div key={i} className="flex items-center gap-3 rounded border border-red-100 bg-white p-3">
                            <XCircle className="h-4 w-4 text-red-500 shrink-0" />
                            <div className="flex-1">
                              <div className="flex items-center gap-2">
                                <span className="text-xs font-medium text-slate-700">{fc.name}</span>
                                <StatusBadge variant={typeLabels[fc.type].variant}>
                                  {typeLabels[fc.type].label}
                                </StatusBadge>
                              </div>
                              <p className="mt-1 font-mono text-[11px] text-red-600">{fc.error}</p>
                            </div>
                            <span className="text-[11px] text-slate-400">{fc.module}</span>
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
