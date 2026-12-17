'use client';

import { useState } from 'react';
import { Plus, Search, Upload, Download, FileSpreadsheet, FileJson, Database } from 'lucide-react';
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
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';

interface DataSet {
  id: number;
  name: string;
  source: 'yaml' | 'json' | 'excel' | 'csv' | 'database';
  rows: number;
  columns: number;
  boundCases: number;
  updatedAt: string;
  version: string;
}

const dataSets: DataSet[] = [
  { id: 1, name: '用户登录数据', source: 'excel', rows: 25, columns: 4, boundCases: 3, updatedAt: '2024-12-17', version: 'v3' },
  { id: 2, name: '订单创建参数', source: 'json', rows: 18, columns: 8, boundCases: 2, updatedAt: '2024-12-16', version: 'v2' },
  { id: 3, name: '商品搜索关键词', source: 'csv', rows: 50, columns: 2, boundCases: 1, updatedAt: '2024-12-15', version: 'v1' },
  { id: 4, name: '支付渠道配置', source: 'yaml', rows: 6, columns: 5, boundCases: 4, updatedAt: '2024-12-14', version: 'v5' },
  { id: 5, name: '物流状态映射', source: 'database', rows: 12, columns: 3, boundCases: 2, updatedAt: '2024-12-13', version: 'v2' },
  { id: 6, name: '异常输入数据', source: 'json', rows: 35, columns: 3, boundCases: 5, updatedAt: '2024-12-12', version: 'v1' },
];

const sourceIcons = {
  yaml: FileJson,
  json: FileJson,
  excel: FileSpreadsheet,
  csv: FileSpreadsheet,
  database: Database,
};

const sourceLabels = {
  yaml: 'YAML',
  json: 'JSON',
  excel: 'Excel',
  csv: 'CSV',
  database: '数据库',
};

// Sample data preview
const sampleData = [
  { username: 'testuser01', password: 'Pass@123', expected_code: 200, description: '正常登录' },
  { username: 'testuser02', password: 'wrong_pass', expected_code: 401, description: '密码错误' },
  { username: '', password: 'Pass@123', expected_code: 400, description: '用户名为空' },
  { username: 'testuser01', password: '', expected_code: 400, description: '密码为空' },
  { username: 'nonexist', password: 'Pass@123', expected_code: 404, description: '用户不存在' },
];

export default function DataSetsPage() {
  const [search, setSearch] = useState('');
  const [selectedDataset, setSelectedDataset] = useState<number | null>(1);

  const filtered = dataSets.filter((ds) =>
    ds.name.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div>
      <PageHeader
        title="数据管理"
        description="管理测试数据集，支持多种数据源，与用例逻辑解耦"
        actions={
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm">
              <Upload className="mr-1.5 h-3.5 w-3.5" />
              导入数据
            </Button>
            <Dialog>
              <DialogTrigger asChild>
                <Button size="sm">
                  <Plus className="mr-1.5 h-3.5 w-3.5" />
                  新建数据集
                </Button>
              </DialogTrigger>
              <DialogContent className="max-w-lg">
                <DialogHeader>
                  <DialogTitle>新建数据集</DialogTitle>
                </DialogHeader>
                <div className="space-y-4 pt-2">
                  <div>
                    <label className="text-sm font-medium text-slate-700">数据集名称</label>
                    <Input placeholder="如: 用户登录数据" className="mt-1.5" />
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">数据来源</label>
                    <div className="mt-1.5 grid grid-cols-5 gap-2">
                      {(['excel', 'json', 'yaml', 'csv', 'database'] as const).map((source) => {
                        const Icon = sourceIcons[source];
                        return (
                          <button
                            key={source}
                            className="flex flex-col items-center gap-1.5 rounded-md border border-slate-200 p-3 text-xs hover:border-blue-300 hover:bg-blue-50"
                          >
                            <Icon className="h-5 w-5 text-slate-400" />
                            {sourceLabels[source]}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                  <div>
                    <label className="text-sm font-medium text-slate-700">变量模板</label>
                    <div className="mt-1.5 rounded-md border border-slate-200 bg-slate-50 p-3">
                      <code className="text-xs text-slate-500">
                        {'- username: ${username}\n  password: ${password}\n  expected: ${expected_code}'}
                      </code>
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

      <div className="flex gap-4">
        {/* Dataset List */}
        <div className="w-80 shrink-0 space-y-2">
          <div className="relative mb-3">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              placeholder="搜索数据集..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          {filtered.map((ds) => {
            const Icon = sourceIcons[ds.source];
            const isSelected = selectedDataset === ds.id;
            return (
              <button
                key={ds.id}
                onClick={() => setSelectedDataset(ds.id)}
                className={`w-full rounded-lg border p-3 text-left transition-all ${
                  isSelected
                    ? 'border-blue-200 bg-blue-50/50'
                    : 'border-slate-200 bg-white hover:border-blue-200'
                }`}
              >
                <div className="flex items-center gap-2">
                  <Icon className="h-4 w-4 text-slate-400" />
                  <span className="text-sm font-medium text-slate-700">{ds.name}</span>
                  <span className="ml-auto text-[10px] text-slate-400">{ds.version}</span>
                </div>
                <div className="mt-1.5 flex items-center gap-3 text-[11px] text-slate-500">
                  <span>{ds.rows} 行</span>
                  <span>{ds.columns} 列</span>
                  <span>绑定 {ds.boundCases} 用例</span>
                  <span className="ml-auto">{sourceLabels[ds.source]}</span>
                </div>
              </button>
            );
          })}
        </div>

        {/* Data Preview */}
        <div className="flex-1 rounded-lg border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">数据预览</h3>
              <p className="text-xs text-slate-500 mt-0.5">用户登录数据 - 25 行 x 4 列</p>
            </div>
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" className="h-8 text-xs">
                <Download className="mr-1 h-3 w-3" />
                导出
              </Button>
              <Button variant="outline" size="sm" className="h-8 text-xs">
                编辑数据
              </Button>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50/50">
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">#</th>
                  {Object.keys(sampleData[0]).map((key) => (
                    <th key={key} className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">
                      {key}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sampleData.map((row, index) => (
                  <tr key={index} className="border-b border-slate-50 hover:bg-slate-50/50">
                    <td className="px-4 py-2.5 text-xs text-slate-400">{index + 1}</td>
                    {Object.values(row).map((value, i) => (
                      <td key={i} className="px-4 py-2.5">
                        <span className={`text-xs ${i === 2 ? 'font-mono font-medium text-slate-700' : 'text-slate-600'}`}>
                          {value}
                        </span>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-slate-100 px-5 py-3">
            <p className="text-[11px] text-slate-400">显示前 5 行，共 25 行数据</p>
          </div>
        </div>
      </div>
    </div>
  );
}
