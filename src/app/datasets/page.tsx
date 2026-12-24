'use client';

import { useMemo, useState, useEffect } from 'react';
import { Plus, Search, Upload, Database, FileJson, FileSpreadsheet, Pencil, Trash2, Download, X } from 'lucide-react';
import { toast } from 'sonner';

import { EmptyState, ErrorState, LoadingState } from '@/components/data-state';
import { DataPagination } from '@/components/data-pagination';
import { useConfirm } from '@/components/confirm-provider';
import { PageHeader } from '@/components/page-header';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { useProjects } from '@/components/project-provider';
import { useApi } from '@/hooks/use-api';
import { useCapability } from '@/lib/capability';
import { readUrlParams, writeUrlParams } from '@/hooks/use-url-filters';
import { apiRequest, downloadFile, type Paginated } from '@/lib/api';
import { formatDateTime } from '@/lib/format';
import type { DataSet } from '@/lib/types';

interface RowItem {
  id: number;
  row_index: number;
  data: Record<string, unknown>;
}

type ImportMode = 'replace' | 'append' | 'merge';

/** 编辑单元格时尽量保持原始数据类型 */
function coerceValue(original: unknown, text: string): unknown {
  if (typeof original === 'number' && text.trim() !== '' && !Number.isNaN(Number(text))) {
    return Number(text);
  }
  if (typeof original === 'boolean' && (text === 'true' || text === 'false')) {
    return text === 'true';
  }
  return text;
}

function cellText(value: unknown): string {
  if (value === null || value === undefined) return '';
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

const sourceLabels: Record<string, string> = {
  yaml: 'YAML',
  json: 'JSON',
  excel: 'Excel',
  csv: 'CSV',
  database: '数据库',
};

const emptyForm = { name: '', source: 'json', description: '' };

export default function DataSetsPage() {
  const { selectedId, selected } = useProjects();
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [selectedDataset, setSelectedDataset] = useState<number | null>(null);
  const [open, setOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [rowsText, setRowsText] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [editingCell, setEditingCell] = useState<{ rowId: number; column: string } | null>(null);
  const [cellDraft, setCellDraft] = useState('');
  const [rowSaving, setRowSaving] = useState(false);
  const [rowOpen, setRowOpen] = useState(false);
  const [rowMode, setRowMode] = useState<'fields' | 'json'>('fields');
  const [rowFields, setRowFields] = useState<Array<{ key: string; value: string }>>([]);
  const [rowJson, setRowJson] = useState('');
  const [rowsPage, setRowsPage] = useState(1);
  const [importMode, setImportMode] = useState<ImportMode>('replace');
  const [mergeKey, setMergeKey] = useState('');
  const confirm = useConfirm();
  const can = useCapability();
  const canWrite = can('dataset:write');

  const query = useMemo(() => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (selectedId) params.set('project', String(selectedId));
    if (search) params.set('search', search);
    return `/datasets/?${params.toString()}`;
  }, [selectedId, page, pageSize, search]);

  const datasetApi = useApi<Paginated<DataSet>>(selectedId ? query : null);
  const datasets = datasetApi.data?.results ?? [];
  const activeId = datasets.some((item) => item.id === selectedDataset)
    ? selectedDataset
    : (datasets[0]?.id ?? null);
  const previewApi = useApi<Paginated<RowItem>>(
    activeId ? `/datasets/${activeId}/rows/?page=${rowsPage}&page_size=20` : null
  );
  const active = datasets.find((item) => item.id === activeId) ?? null;
  const rows = previewApi.data?.results ?? [];
  const columns = active?.columns ?? [];

  useEffect(() => {
    setRowsPage(1);
  }, [activeId]);

  // 筛选与分页写入 URL，刷新或分享链接后可恢复
  useEffect(() => {
    const params = readUrlParams(['search', 'page', 'page_size']);
    if (params.search) setSearch(params.search);
    if (params.page) setPage(Number(params.page));
    if (params.page_size) setPageSize(Number(params.page_size));
  }, []);

  useEffect(() => {
    writeUrlParams({
      search,
      page: page > 1 ? page : '',
      page_size: pageSize,
    });
  }, [search, page, pageSize]);

  const openCreate = () => {
    setEditingId(null);
    setForm(emptyForm);
    setOpen(true);
  };

  const openEdit = (dataset: DataSet) => {
    setEditingId(dataset.id);
    setForm({
      name: dataset.name,
      source: dataset.source,
      description: dataset.description,
    });
    setOpen(true);
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedId) return;
    setSaving(true);
    try {
      if (editingId) {
        await apiRequest(`/datasets/${editingId}/`, { method: 'PATCH', body: form });
        toast.success('数据集已更新');
        setOpen(false);
        datasetApi.refresh();
      } else {
        const created = await apiRequest<DataSet>('/datasets/', {
          method: 'POST',
          body: { ...form, project: selectedId },
        });
        toast.success('数据集创建成功');
        setOpen(false);
        setForm(emptyForm);
        await datasetApi.refresh();
        setSelectedDataset(created.id);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (dataset: DataSet) => {
    const confirmed = await confirm({
      title: '删除数据集',
      description: `确认删除数据集「${dataset.name}」及其全部数据行？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/datasets/${dataset.id}/`, { method: 'DELETE' });
      toast.success('数据集已删除');
      if (activeId === dataset.id) setSelectedDataset(null);
      datasetApi.refresh();
      previewApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const handleExport = async (dataset: DataSet, fmt: 'csv' | 'xlsx' = 'csv') => {
    try {
      await downloadFile(
        `/datasets/${dataset.id}/export/?fmt=${fmt}`,
        `${dataset.name}.${fmt}`
      );
      toast.success(`数据集已导出为 ${fmt.toUpperCase()}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '导出失败');
    }
  };

  const handleImport = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeId) return;
    if (importMode === 'merge' && !mergeKey.trim()) {
      toast.error('合并导入需要指定用于匹配的字段');
      return;
    }
    setSaving(true);
    try {
      if (file) {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('mode', importMode);
        if (importMode === 'merge') formData.append('key', mergeKey.trim());
        await apiRequest(`/datasets/${activeId}/import/`, {
          method: 'POST',
          formData,
        });
      } else {
        const parsed = JSON.parse(rowsText || '[]');
        if (!Array.isArray(parsed)) throw new Error('请提供 JSON 数组');
        await apiRequest(`/datasets/${activeId}/import/`, {
          method: 'POST',
          body: {
            rows: parsed,
            mode: importMode,
            ...(importMode === 'merge' ? { key: mergeKey.trim() } : {}),
          },
        });
      }
      toast.success('数据导入成功');
      setImportOpen(false);
      setRowsText('');
      setFile(null);
      setRowsPage(1);
      datasetApi.refresh();
      previewApi.refresh();
    } catch (err) {
      toast.error(
        err instanceof SyntaxError
          ? '数据 JSON 格式不正确'
          : err instanceof Error
            ? err.message
            : '导入失败'
      );
    } finally {
      setSaving(false);
    }
  };

  const saveCell = async (row: RowItem, column: string) => {
    if (!activeId) return;
    const original = row.data?.[column];
    const next = coerceValue(original, cellDraft);
    setEditingCell(null);
    if (cellText(original) === cellText(next)) return;
    try {
      await apiRequest(`/datasets/${activeId}/rows/${row.id}/`, {
        method: 'PATCH',
        body: { data: { [column]: next } },
      });
      previewApi.refresh();
      datasetApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '单元格保存失败');
    }
  };

  const openAddRow = () => {
    if (!activeId) return;
    setRowMode('fields');
    // 以现有列为骨架；数据集还没有列时留一个空字段，便于自定义字段名
    setRowFields(
      columns.length > 0
        ? columns.map((column) => ({ key: column, value: '' }))
        : [{ key: '', value: '' }]
    );
    setRowJson('');
    setRowOpen(true);
  };

  /** 字段值按字面量推断类型：数字 / 布尔 / null 还原，其余按文本保存 */
  const inferValue = (text: string): unknown => {
    const trimmed = text.trim();
    if (trimmed === '') return '';
    if (trimmed === 'null') return null;
    if (trimmed === 'true') return true;
    if (trimmed === 'false') return false;
    if (/^-?\d+(\.\d+)?$/.test(trimmed)) return Number(trimmed);
    return text;
  };

  const handleCreateRows = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeId) return;

    let payloads: Array<Record<string, unknown>> = [];
    if (rowMode === 'json') {
      try {
        const parsed = JSON.parse(rowJson || 'null');
        const list = Array.isArray(parsed) ? parsed : [parsed];
        payloads = list.filter(
          (item) => item && typeof item === 'object' && !Array.isArray(item)
        ) as Array<Record<string, unknown>>;
        if (payloads.length === 0) throw new Error('请粘贴 JSON 对象或对象数组');
      } catch (err) {
        toast.error(
          err instanceof SyntaxError
            ? 'JSON 格式不正确'
            : err instanceof Error
              ? err.message
              : 'JSON 解析失败'
        );
        return;
      }
    } else {
      const data: Record<string, unknown> = {};
      rowFields.forEach((field) => {
        const key = field.key.trim();
        if (!key) return;
        data[key] = inferValue(field.value);
      });
      if (Object.keys(data).length === 0) {
        toast.error('请至少填写一个字段名');
        return;
      }
      payloads = [data];
    }

    setRowSaving(true);
    try {
      for (const data of payloads) {
        await apiRequest(`/datasets/${activeId}/rows/`, {
          method: 'POST',
          body: { data },
        });
      }
      toast.success(`已新增 ${payloads.length} 行数据`);
      setRowOpen(false);
      previewApi.refresh();
      datasetApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '新增行失败');
    } finally {
      setRowSaving(false);
    }
  };

  const handleDeleteRow = async (row: RowItem) => {
    if (!activeId) return;
    const confirmed = await confirm({
      title: '删除数据行',
      description: `确认删除第 ${row.row_index + 1} 行数据？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/datasets/${activeId}/rows/${row.id}/`, { method: 'DELETE' });
      toast.success('数据行已删除');
      previewApi.refresh();
      datasetApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除行失败');
    }
  };

  if (!selectedId) {
    return (
      <div>
        <PageHeader title="数据管理" description="管理测试数据集，与用例逻辑解耦" />
        <EmptyState message="请先创建并选择项目" />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="数据管理"
        description={`${selected?.name ?? ''} 的数据集，支持 JSON / CSV / YAML / Excel 导入`}
        actions={
          canWrite ? (
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setImportOpen(true)}
                disabled={!activeId}
              >
                <Upload className="mr-1.5 h-3.5 w-3.5" />
                导入数据
              </Button>
              <Button size="sm" onClick={openCreate}>
                <Plus className="mr-1.5 h-3.5 w-3.5" />
                新建数据集
              </Button>
            </div>
          ) : (
            <span className="text-xs text-slate-400">只读角色：如需编辑请联系管理员开通数据权限</span>
          )
        }
      />

      <div className="mb-4 flex items-center gap-3">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索数据集..."
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            className="pl-9"
          />
        </div>
        <span className="ml-auto text-xs text-slate-400">共 {datasetApi.data?.count ?? 0} 个数据集</span>
      </div>

      {datasetApi.loading ? (
        <LoadingState />
      ) : datasetApi.error ? (
        <ErrorState message={datasetApi.error} onRetry={datasetApi.refresh} />
      ) : datasets.length === 0 ? (
        <EmptyState message="暂无数据集" hint="新建数据集后可导入测试数据" />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white lg:col-span-2">
            <table className="w-full">
              <thead>
                <tr className="border-b border-slate-100">
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">数据集</th>
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">来源</th>
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">规模</th>
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">绑定用例</th>
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">版本</th>
                  <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">更新时间</th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
                </tr>
              </thead>
              <tbody>
                {datasets.map((dataset) => {
                  const SourceIcon =
                    dataset.source === 'excel' || dataset.source === 'csv'
                      ? FileSpreadsheet
                      : dataset.source === 'database'
                        ? Database
                        : FileJson;
                  return (
                    <tr
                      key={dataset.id}
                      onClick={() => setSelectedDataset(dataset.id)}
                      className={`cursor-pointer border-b border-slate-50 transition-colors hover:bg-slate-50/60 ${
                        dataset.id === activeId ? 'bg-blue-50/40' : ''
                      }`}
                    >
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-2">
                          <SourceIcon className="h-4 w-4 text-slate-400" />
                          <div>
                            <div className="text-sm font-medium text-slate-700">{dataset.name}</div>
                            <div className="text-[11px] text-slate-400">
                              {dataset.description || '暂无描述'}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-500">
                        {sourceLabels[dataset.source] ?? dataset.source}
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-500">
                        {dataset.rows_count} 行 / {dataset.columns_count} 列
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-500">{dataset.bound_cases}</td>
                      <td className="px-5 py-3">
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                          {dataset.version_label}
                        </span>
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-500">
                        {formatDateTime(dataset.updated_at)}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-end gap-0.5">
                          <button
                            type="button"
                            title="导出 CSV"
                            onClick={(event) => {
                              event.stopPropagation();
                              handleExport(dataset, 'csv');
                            }}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                          >
                            <Download className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            title="导出 XLSX"
                            onClick={(event) => {
                              event.stopPropagation();
                              handleExport(dataset, 'xlsx');
                            }}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-emerald-600"
                          >
                            <FileSpreadsheet className="h-3.5 w-3.5" />
                          </button>
                          {canWrite && (
                            <>
                              <button
                                type="button"
                                title="编辑数据集"
                                onClick={(event) => {
                                  event.stopPropagation();
                                  openEdit(dataset);
                                }}
                                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                              >
                                <Pencil className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                title="删除数据集"
                                onClick={(event) => {
                                  event.stopPropagation();
                                  handleDelete(dataset);
                                }}
                                className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white">
            <div className="border-b border-slate-100 px-5 py-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">数据预览</h3>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {active ? `${active.name} · 共 ${active.rows_count} 行` : '请选择数据集'}
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    点击单元格直接编辑，回车保存、Esc 取消；新增行可一次填写多个字段
                  </p>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  className="h-7 shrink-0 text-xs"
                  onClick={openAddRow}
                  disabled={!activeId || rowSaving || !canWrite}
                >
                  <Plus className="mr-1 h-3 w-3" />
                  新增行
                </Button>
              </div>
            </div>
            {previewApi.loading ? (
              <LoadingState label="加载预览..." />
            ) : previewApi.error ? (
              <ErrorState message={previewApi.error} onRetry={previewApi.refresh} />
            ) : rows.length === 0 ? (
              <EmptyState message="暂无数据" hint="点击右上角「新增行」手工录入，或导入数据" />
            ) : (
              <div className="max-h-96 overflow-auto">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="w-10 px-2 py-2 text-left font-medium text-slate-400">#</th>
                      {columns.map((column) => (
                        <th
                          key={column}
                          className="whitespace-nowrap px-3 py-2 text-left font-medium text-slate-500"
                        >
                          {column}
                        </th>
                      ))}
                      <th className="w-8 px-2 py-2" />
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => (
                      <tr key={row.id} className="group border-t border-slate-50">
                        <td className="px-2 py-1.5 text-[11px] text-slate-400">
                          {row.row_index + 1}
                        </td>
                        {columns.map((column) => {
                          const isEditing =
                            editingCell?.rowId === row.id && editingCell.column === column;
                          return (
                            <td
                              key={column}
                              className={`px-1 py-1.5 font-mono text-[11px] text-slate-600 ${
                                canWrite ? 'cursor-text hover:bg-blue-50/60' : ''
                              }`}
                              onClick={() => {
                                if (!canWrite) return;
                                setEditingCell({ rowId: row.id, column });
                                setCellDraft(cellText(row.data?.[column]));
                              }}
                            >
                              {isEditing ? (
                                <input
                                  autoFocus
                                  className="w-full min-w-16 rounded border border-blue-400 px-1 py-0.5 font-mono text-[11px] outline-none"
                                  value={cellDraft}
                                  onChange={(event) => setCellDraft(event.target.value)}
                                  onBlur={() => saveCell(row, column)}
                                  onKeyDown={(event) => {
                                    if (event.key === 'Enter') saveCell(row, column);
                                    if (event.key === 'Escape') setEditingCell(null);
                                  }}
                                />
                              ) : (
                                cellText(row.data?.[column]) || '-'
                              )}
                            </td>
                          );
                        })}
                        <td className="px-1 py-1.5">
                          {canWrite && (
                            <button
                              type="button"
                              title="删除该行"
                              onClick={() => handleDeleteRow(row)}
                              className="rounded p-0.5 text-slate-300 opacity-0 hover:bg-red-50 hover:text-red-500 group-hover:opacity-100"
                            >
                              <X className="h-3 w-3" />
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-2">
              <span className="text-[11px] text-slate-400">
                第 {previewApi.data?.page ?? rowsPage} / {previewApi.data?.total_pages ?? 1} 页 ·
                共 {previewApi.data?.count ?? active?.rows_count ?? 0} 行
              </span>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  className="h-7 px-2 text-xs"
                  disabled={(previewApi.data?.page ?? rowsPage) <= 1}
                  onClick={() => setRowsPage((value) => Math.max(1, value - 1))}
                >
                  上一页
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  className="h-7 px-2 text-xs"
                  disabled={(previewApi.data?.page ?? rowsPage) >= (previewApi.data?.total_pages ?? 1)}
                  onClick={() => setRowsPage((value) => value + 1)}
                >
                  下一页
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}
      {!datasetApi.loading && !datasetApi.error && (
        <DataPagination
          page={datasetApi.data?.page ?? page}
          pageSize={datasetApi.data?.page_size ?? pageSize}
          total={datasetApi.data?.count ?? 0}
          totalPages={datasetApi.data?.total_pages ?? 1}
          onPageChange={setPage}
          onPageSizeChange={(size) => {
            setPageSize(size);
            setPage(1);
          }}
        />
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{editingId ? '编辑数据集' : '新建数据集'}</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleSubmit}>
            <div>
              <label className="text-sm font-medium text-slate-700">数据集名称</label>
              <Input
                placeholder="如: 用户登录数据"
                className="mt-1.5"
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
                required
              />
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">数据来源</label>
              <select
                className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                value={form.source}
                onChange={(event) => setForm({ ...form, source: event.target.value })}
              >
                {Object.entries(sourceLabels).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">描述</label>
              <Input
                placeholder="数据集用途说明"
                className="mt-1.5"
                value={form.description}
                onChange={(event) => setForm({ ...form, description: event.target.value })}
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setOpen(false)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={saving}>
                {saving ? '保存中...' : '保存'}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={importOpen} onOpenChange={setImportOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>导入数据 · {active?.name ?? ''}</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleImport}>
            <div>
              <label className="text-sm font-medium text-slate-700">导入模式</label>
              <div className="mt-1.5 flex items-center gap-2">
                {[
                  { value: 'replace', label: '覆盖', hint: '清空原有数据后写入' },
                  { value: 'append', label: '追加', hint: '保留原有数据追加' },
                  { value: 'merge', label: '合并', hint: '按指定字段更新同一条数据' },
                ].map((item) => (
                  <button
                    key={item.value}
                    type="button"
                    title={item.hint}
                    onClick={() => setImportMode(item.value as ImportMode)}
                    className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                      importMode === item.value
                        ? 'border-blue-500 bg-blue-50 text-blue-700'
                        : 'border-slate-200 text-slate-500 hover:bg-slate-50'
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
                {importMode === 'merge' && (
                  <Input
                    className="h-8 w-48 text-xs"
                    placeholder="匹配字段，如 username"
                    value={mergeKey}
                    onChange={(event) => setMergeKey(event.target.value)}
                  />
                )}
              </div>
              <p className="mt-1 text-[11px] text-slate-400">
                {importMode === 'merge'
                  ? '合并模式按匹配字段更新已存在的数据行，不存在则新增'
                  : importMode === 'append'
                    ? '追加模式保留原有数据，仅在末尾新增记录'
                    : '覆盖模式会清空该数据集原有数据行'}
              </p>
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">上传文件（可选）</label>
              <input
                type="file"
                accept=".json,.csv,.yaml,.yml,.xlsx"
                className="mt-1.5 block w-full rounded-md border border-slate-200 p-2 text-xs text-slate-600"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
              <p className="mt-1 text-[11px] text-slate-400">
                支持 JSON / CSV / YAML / Excel，上传后优先使用文件内容
              </p>
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">或粘贴 JSON 数组</label>
              <textarea
                className="mt-1.5 h-48 w-full rounded-md border border-slate-200 p-3 font-mono text-xs outline-none focus:border-blue-400"
                placeholder='[{"username": "testuser01", "password": "Pass@123"}]'
                value={rowsText}
                onChange={(event) => setRowsText(event.target.value)}
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setImportOpen(false)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={saving}>
                {saving ? '导入中...' : '导入'}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={rowOpen} onOpenChange={setRowOpen}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>新增数据行</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleCreateRows}>
            <div className="flex items-center gap-1 rounded-md bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => setRowMode('fields')}
                className={`flex-1 rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                  rowMode === 'fields' ? 'bg-white text-blue-600 shadow-sm' : 'text-slate-500'
                }`}
              >
                按字段填写
              </button>
              <button
                type="button"
                onClick={() => setRowMode('json')}
                className={`flex-1 rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                  rowMode === 'json' ? 'bg-white text-blue-600 shadow-sm' : 'text-slate-500'
                }`}
              >
                粘贴 JSON
              </button>
            </div>

            {rowMode === 'fields' ? (
              <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                {rowFields.map((field, index) => (
                  <div key={index} className="flex items-center gap-2">
                    <Input
                      className="h-8 w-40 font-mono text-xs"
                      placeholder="字段名"
                      value={field.key}
                      onChange={(event) => {
                        const next = [...rowFields];
                        next[index] = { ...field, key: event.target.value };
                        setRowFields(next);
                      }}
                    />
                    <Input
                      className="h-8 flex-1 font-mono text-xs"
                      placeholder="字段值"
                      value={field.value}
                      onChange={(event) => {
                        const next = [...rowFields];
                        next[index] = { ...field, value: event.target.value };
                        setRowFields(next);
                      }}
                    />
                    <button
                      type="button"
                      title="移除该字段"
                      onClick={() => setRowFields(rowFields.filter((_, i) => i !== index))}
                      className="rounded p-1 text-slate-300 hover:bg-red-50 hover:text-red-500"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-7 text-xs"
                  onClick={() => setRowFields([...rowFields, { key: '', value: '' }])}
                >
                  <Plus className="mr-1 h-3 w-3" />
                  添加字段
                </Button>
                <p className="text-[11px] text-slate-400">
                  字段名可自由填写，不受已有列限制；数字、true/false、null 会按对应类型保存，其余按文本。
                  需要嵌套对象或数组请用「粘贴 JSON」。
                </p>
              </div>
            ) : (
              <div>
                <textarea
                  className="h-56 w-full rounded-md border border-slate-200 p-3 font-mono text-xs outline-none focus:border-blue-400"
                  placeholder={'{"username": "testuser01", "age": 18, "vip": true}\n\n也支持对象数组一次插入多行：\n[{"username": "a"}, {"username": "b"}]'}
                  value={rowJson}
                  onChange={(event) => setRowJson(event.target.value)}
                />
                <p className="mt-1 text-[11px] text-slate-400">
                  支持单个 JSON 对象或对象数组，数组会按顺序逐行插入
                </p>
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setRowOpen(false)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={rowSaving}>
                {rowSaving ? '保存中...' : '保存记录'}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
