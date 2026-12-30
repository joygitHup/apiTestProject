'use client';

import Link from 'next/link';
import {
  TrendingUp,
  CheckCircle2,
  Clock,
  PlayCircle,
  Globe,
  FileText,
} from 'lucide-react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
} from 'recharts';

import { EmptyState, ErrorState, LoadingState } from '@/components/data-state';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { useApi } from '@/hooks/use-api';
import { formatDuration, runStatusMap } from '@/lib/format';
import type { DashboardSummary } from '@/lib/types';

const statCards = [
  { key: 'api_total', label: '接口总数', icon: Globe, suffix: '' },
  { key: 'case_total', label: '用例总数', icon: FileText, suffix: '' },
  { key: 'today_runs', label: '今日执行', icon: PlayCircle, suffix: '' },
  { key: 'pass_rate', label: '近 7 天通过率', icon: CheckCircle2, suffix: '%' },
] as const;

export default function DashboardPage() {
  const { data, loading, error, refresh } = useApi<DashboardSummary>(
    '/dashboard/summary/'
  );

  if (loading) return <LoadingState label="正在加载仪表盘..." />;
  if (error) return <ErrorState message={error} onRetry={refresh} />;
  if (!data) return <EmptyState message="暂无统计数据" />;

  return (
    <div>
      <PageHeader title="仪表盘" description="接口与 UI 自动化测试平台概览" />

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {statCards.map((card) => {
          const Icon = card.icon;
          const value = data.stats[card.key];
          return (
            <div key={card.key} className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex items-center justify-between">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-50">
                  <Icon className="h-4.5 w-4.5 text-blue-600" />
                </div>
                <TrendingUp className="h-4 w-4 text-slate-300" />
              </div>
              <div className="mt-3">
                <p className="text-2xl font-bold text-slate-900">
                  {value}
                  {card.suffix}
                </p>
                <p className="mt-0.5 text-xs text-slate-500">{card.label}</p>
              </div>
            </div>
          );
        })}
      </div>

      <div className="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">执行趋势</h3>
              <p className="mt-0.5 text-xs text-slate-500">近 7 天用例执行通过/失败趋势</p>
            </div>
            <div className="flex items-center gap-4 text-xs">
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                通过
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-red-400" />
                失败
              </span>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={data.trend}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0' }} />
              <Area type="monotone" dataKey="passed" name="通过" stroke="#10b981" fill="#10b98120" strokeWidth={2} />
              <Area type="monotone" dataKey="failed" name="失败" stroke="#f87171" fill="#f8717120" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="mb-4">
            <h3 className="text-sm font-semibold text-slate-900">模块分布</h3>
            <p className="mt-0.5 text-xs text-slate-500">近 7 天各模块用例结果分布</p>
          </div>
          {data.module_distribution.length === 0 ? (
            <EmptyState message="暂无执行数据" />
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={data.module_distribution} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="module" tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} width={72} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0' }} />
                <Bar dataKey="passed" name="通过" fill="#10b981" radius={[0, 4, 4, 0]} barSize={14} />
                <Bar dataKey="failed" name="失败" fill="#f87171" radius={[0, 4, 4, 0]} barSize={14} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">最近执行</h3>
            <p className="mt-0.5 text-xs text-slate-500">最新的测试执行记录</p>
          </div>
          <Link href="/runs" className="text-xs font-medium text-blue-600 hover:text-blue-700">
            查看全部
          </Link>
        </div>
        {data.recent_runs.length === 0 ? (
          <EmptyState message="暂无执行记录" hint="在测试套件中点击执行即可生成记录" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-slate-100">
                  <th className="px-5 py-3 text-left text-xs font-medium text-slate-500">执行ID</th>
                  <th className="px-5 py-3 text-left text-xs font-medium text-slate-500">测试套件</th>
                  <th className="px-5 py-3 text-left text-xs font-medium text-slate-500">环境</th>
                  <th className="px-5 py-3 text-left text-xs font-medium text-slate-500">状态</th>
                  <th className="px-5 py-3 text-left text-xs font-medium text-slate-500">通过率</th>
                  <th className="px-5 py-3 text-left text-xs font-medium text-slate-500">耗时</th>
                  <th className="px-5 py-3 text-left text-xs font-medium text-slate-500">时间</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_runs.map((run) => {
                  const status = runStatusMap[run.status];
                  return (
                    <tr key={run.run_id} className="border-b border-slate-50 transition-colors hover:bg-slate-50/50">
                      <td className="px-5 py-3">
                        <span className="font-mono text-xs font-medium text-blue-600">{run.id}</span>
                      </td>
                      <td className="px-5 py-3 text-sm text-slate-700">{run.suite}</td>
                      <td className="px-5 py-3">
                        <span className="inline-flex items-center rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-600">
                          {run.environment || '-'}
                        </span>
                      </td>
                      <td className="px-5 py-3">
                        <StatusBadge variant={status.variant}>{status.label}</StatusBadge>
                      </td>
                      <td className="px-5 py-3 text-sm font-medium text-slate-700">
                        {run.status === 'passed' || run.status === 'failed'
                          ? `${run.pass_rate}%`
                          : '-'}
                      </td>
                      <td className="px-5 py-3 text-sm text-slate-500">
                        {formatDuration(run.duration_ms)}
                      </td>
                      <td className="px-5 py-3 text-sm text-slate-500">
                        <span className="flex items-center gap-1">
                          <Clock className="h-3 w-3" />
                          {new Date(run.created_at).toLocaleString('zh-CN', { hour12: false })}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
