'use client';

import {
  TrendingUp,
  CheckCircle2,
  XCircle,
  Clock,
  PlayCircle,
  AlertTriangle,
  ArrowUpRight,
  ArrowDownRight,
  Activity,
  Globe,
  FileText,
} from 'lucide-react';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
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
  Cell,
} from 'recharts';

const trendData = [
  { date: '12/11', pass: 85, fail: 12 },
  { date: '12/12', pass: 92, fail: 8 },
  { date: '12/13', pass: 88, fail: 15 },
  { date: '12/14', pass: 95, fail: 5 },
  { date: '12/15', pass: 91, fail: 9 },
  { date: '12/16', pass: 97, fail: 3 },
  { date: '12/17', pass: 94, fail: 6 },
];

const moduleData = [
  { name: '用户模块', pass: 45, fail: 2 },
  { name: '订单模块', pass: 38, fail: 5 },
  { name: '支付模块', pass: 28, fail: 1 },
  { name: '商品模块', pass: 52, fail: 3 },
  { name: '物流模块', pass: 19, fail: 4 },
];

const recentRuns = [
  { id: 'RUN-2847', suite: '订单回归测试', env: 'staging', status: 'passed', passRate: '98.5%', duration: '3m 42s', time: '10 分钟前' },
  { id: 'RUN-2846', suite: '支付接口全量', env: 'test', status: 'failed', passRate: '92.1%', duration: '5m 18s', time: '25 分钟前' },
  { id: 'RUN-2845', suite: '用户模块冒烟', env: 'test', status: 'passed', passRate: '100%', duration: '1m 05s', time: '1 小时前' },
  { id: 'RUN-2844', suite: '商品搜索接口', env: 'staging', status: 'passed', passRate: '96.7%', duration: '2m 33s', time: '2 小时前' },
  { id: 'RUN-2843', suite: '物流跟踪接口', env: 'prod', status: 'running', passRate: '-', duration: '-', time: '进行中' },
  { id: 'RUN-2842', suite: '全量回归测试', env: 'test', status: 'failed', passRate: '87.3%', duration: '12m 07s', time: '3 小时前' },
];

const stats = [
  { label: '接口总数', value: '186', change: '+12', up: true, icon: Globe },
  { label: '用例总数', value: '1,247', change: '+38', up: true, icon: FileText },
  { label: '今日执行', value: '342', change: '+15%', up: true, icon: PlayCircle },
  { label: '通过率', value: '96.2%', change: '+2.1%', up: true, icon: CheckCircle2 },
];

export default function DashboardPage() {
  return (
    <div>
      <PageHeader
        title="仪表盘"
        description="接口自动化测试平台概览"
      />

      {/* Stats Cards */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        {stats.map((stat) => {
          const Icon = stat.icon;
          return (
            <div key={stat.label} className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex items-center justify-between">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-50">
                  <Icon className="h-4.5 w-4.5 text-blue-600" />
                </div>
                <span className={`flex items-center gap-0.5 text-xs font-medium ${stat.up ? 'text-emerald-600' : 'text-red-600'}`}>
                  {stat.up ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
                  {stat.change}
                </span>
              </div>
              <div className="mt-3">
                <p className="text-2xl font-bold text-slate-900">{stat.value}</p>
                <p className="text-xs text-slate-500 mt-0.5">{stat.label}</p>
              </div>
            </div>
          );
        })}
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-3 gap-4 mb-6">
        {/* Trend Chart */}
        <div className="col-span-2 rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">执行趋势</h3>
              <p className="text-xs text-slate-500 mt-0.5">近 7 天用例执行通过/失败趋势</p>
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
            <AreaChart data={trendData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <Tooltip
                contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0' }}
              />
              <Area type="monotone" dataKey="pass" stroke="#10b981" fill="#10b98120" strokeWidth={2} />
              <Area type="monotone" dataKey="fail" stroke="#f87171" fill="#f8717120" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        {/* Module Distribution */}
        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="mb-4">
            <h3 className="text-sm font-semibold text-slate-900">模块分布</h3>
            <p className="text-xs text-slate-500 mt-0.5">各模块用例通过/失败分布</p>
          </div>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={moduleData} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" horizontal={false} />
              <XAxis type="number" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="name" tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} width={60} />
              <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0' }} />
              <Bar dataKey="pass" fill="#10b981" radius={[0, 4, 4, 0]} barSize={14} />
              <Bar dataKey="fail" fill="#f87171" radius={[0, 4, 4, 0]} barSize={14} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Recent Runs */}
      <div className="rounded-lg border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">最近执行</h3>
            <p className="text-xs text-slate-500 mt-0.5">最新的测试执行记录</p>
          </div>
          <button className="text-xs font-medium text-blue-600 hover:text-blue-700">查看全部</button>
        </div>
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
              {recentRuns.map((run) => (
                <tr key={run.id} className="border-b border-slate-50 hover:bg-slate-50/50 transition-colors">
                  <td className="px-5 py-3">
                    <span className="font-mono text-xs font-medium text-blue-600">{run.id}</span>
                  </td>
                  <td className="px-5 py-3 text-sm text-slate-700">{run.suite}</td>
                  <td className="px-5 py-3">
                    <span className="inline-flex items-center rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-600">
                      {run.env}
                    </span>
                  </td>
                  <td className="px-5 py-3">
                    {run.status === 'passed' && <StatusBadge variant="success">通过</StatusBadge>}
                    {run.status === 'failed' && <StatusBadge variant="error">失败</StatusBadge>}
                    {run.status === 'running' && <StatusBadge variant="info">执行中</StatusBadge>}
                  </td>
                  <td className="px-5 py-3 text-sm font-medium text-slate-700">{run.passRate}</td>
                  <td className="px-5 py-3 text-sm text-slate-500">{run.duration}</td>
                  <td className="px-5 py-3 text-sm text-slate-500">{run.time}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
