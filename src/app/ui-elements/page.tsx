'use client';

/**
 * UI 元素库：维护候选定位器（多候选回退），保存前可用试定位接口实时校验。
 */
import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Crosshair,
  HelpCircle,
  Link2,
  LocateFixed,
  Pencil,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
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
import { useDebouncedValue } from '@/hooks/use-debounced-value';
import { readUrlParams, writeUrlParams } from '@/hooks/use-url-filters';
import { apiRequest, type Paginated } from '@/lib/api';
import { useCapability } from '@/lib/capability';
import { formatDateTime } from '@/lib/format';
import { UI_LOCATOR_PLACEHOLDERS, UI_LOCATOR_TYPES } from '@/lib/ui-meta';
import type {
  BrowserName,
  UiElement,
  UiElementHealthResult,
  UiElementUsageList,
  UiLocator,
  UiProbeResult,
} from '@/lib/types';

// 定位器类型以 lib/ui-meta.ts 为唯一来源（对应后端 schema.LOCATOR_TYPES）
const LOCATOR_TYPE_OPTIONS = UI_LOCATOR_TYPES.map((item) => ({
  code: item.value,
  label: item.title,
}));

const BROWSER_OPTIONS: BrowserName[] = ['chromium', 'firefox', 'webkit'];

interface ElementForm {
  name: string;
  page: string;
  description: string;
  /** 巡检入口地址，定时巡检与「巡检」按钮默认使用 */
  healthUrl: string;
  locators: UiLocator[];
}

const emptyForm: ElementForm = {
  name: '',
  page: '默认页面',
  description: '',
  healthUrl: '',
  locators: [{ type: 'css', value: '' }],
};

const locatorPlaceholder = UI_LOCATOR_PLACEHOLDERS;

export default function UiElementsPage() {
  const { selectedId, selected } = useProjects();
  // 输入框即时回显，查询用防抖值，避免每敲一个字符发一次请求
  const [searchInput, setSearchInput] = useState('');
  const search = useDebouncedValue(searchInput.trim());
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  // 健康状态筛选：让「已经失效」的元素能被直接捞出来处理
  const [healthFilter, setHealthFilter] = useState('');
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<ElementForm>(emptyForm);
  const [probeOpen, setProbeOpen] = useState(false);
  const [probeUrl, setProbeUrl] = useState('');
  const [probeBrowser, setProbeBrowser] = useState<BrowserName>('chromium');
  const [probing, setProbing] = useState(false);
  const [probeResult, setProbeResult] = useState<UiProbeResult | null>(null);
  const [probeLocators, setProbeLocators] = useState<UiLocator[]>([]);
  const [helpOpen, setHelpOpen] = useState(false);
  // 元素巡检：按上次巡检地址复检，未巡检过的元素需要手填页面地址
  const [healthOpen, setHealthOpen] = useState(false);
  const [healthTarget, setHealthTarget] = useState<UiElement | null>(null);
  const [healthUrl, setHealthUrl] = useState('');
  const [healthBrowser, setHealthBrowser] = useState<BrowserName>('chromium');
  const [healthRunning, setHealthRunning] = useState(false);
  const [healthResult, setHealthResult] = useState<UiElementHealthResult | null>(null);
  // 元素引用关系：删除前确认影响面
  const [usageOpen, setUsageOpen] = useState(false);
  const [usageTarget, setUsageTarget] = useState<UiElement | null>(null);
  const [usages, setUsages] = useState<UiElementUsageList | null>(null);
  const [usageLoading, setUsageLoading] = useState(false);
  const confirm = useConfirm();
  const can = useCapability();
  const canWrite = can('uielement:write');

  const query = useMemo(() => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (selectedId) params.set('project', String(selectedId));
    if (search) params.set('search', search);
    if (healthFilter) params.set('health_status', healthFilter);
    return `/ui-elements/?${params.toString()}`;
  }, [selectedId, page, pageSize, search, healthFilter]);

  const elementApi = useApi<Paginated<UiElement>>(selectedId ? query : null);
  const elements = elementApi.data?.results ?? [];

  useEffect(() => {
    const params = readUrlParams(['search', 'page', 'page_size', 'health_status']);
    if (params.search) setSearchInput(params.search);
    if (params.page) setPage(Number(params.page));
    if (params.page_size) setPageSize(Number(params.page_size));
    if (params.health_status) setHealthFilter(params.health_status);
  }, []);

  useEffect(() => {
    // 搜索条件变化后回到第一页，避免停留在越界页码
    setPage(1);
  }, [search, healthFilter]);

  useEffect(() => {
    writeUrlParams({
      search,
      health_status: healthFilter,
      page: page > 1 ? page : '',
      page_size: pageSize,
    });
  }, [search, page, pageSize]);

  const openCreate = () => {
    setEditingId(null);
    setForm({ ...emptyForm, locators: [{ type: 'css', value: '' }] });
    setOpen(true);
  };

  const openEdit = (element: UiElement) => {
    setEditingId(element.id);
    setForm({
      name: element.name,
      page: element.page,
      description: element.description,
      healthUrl: element.health_url ?? '',
      locators: element.locators.length
        ? element.locators.map((item) => ({ ...item }))
        : [{ type: 'css', value: '' }],
    });
    setOpen(true);
  };

  const updateLocator = (index: number, patch: Partial<UiLocator>) => {
    setForm((current) => ({
      ...current,
      locators: current.locators.map((item, position) =>
        position === index ? { ...item, ...patch } : item
      ),
    }));
  };

  const addLocator = () => {
    setForm((current) => ({
      ...current,
      locators: [...current.locators, { type: 'css', value: '' }],
    }));
  };

  const removeLocator = (index: number) => {
    setForm((current) => ({
      ...current,
      locators:
        current.locators.length <= 1
          ? current.locators
          : current.locators.filter((_, position) => position !== index),
    }));
  };

  const cleanedLocators = (): UiLocator[] =>
    form.locators
      .map((item) => ({
        type: item.type,
        value: (item.value || '').trim(),
        ...(item.type === 'role' && item.name ? { name: item.name.trim() } : {}),
        ...(item.exact ? { exact: true } : {}),
      }))
      .filter((item) => item.value);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedId) return;
    const locators = cleanedLocators();
    if (!form.name.trim()) {
      toast.error('请填写元素名称');
      return;
    }
    if (!locators.length) {
      toast.error('请至少配置一个定位器');
      return;
    }
    setSaving(true);
    try {
      const body = {
        project: selectedId,
        name: form.name.trim(),
        page: form.page.trim() || '默认页面',
        description: form.description.trim(),
        health_url: form.healthUrl.trim(),
        locators,
      };
      if (editingId) {
        await apiRequest(`/ui-elements/${editingId}/`, { method: 'PATCH', body });
        toast.success('元素已更新');
      } else {
        await apiRequest('/ui-elements/', { method: 'POST', body });
        toast.success('元素已创建');
      }
      setOpen(false);
      elementApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (element: UiElement) => {
    const confirmed = await confirm({
      title: '删除 UI 元素',
      description: `确认删除元素「${element.name}」？引用该元素的用例将无法定位目标。`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/ui-elements/${element.id}/`, { method: 'DELETE' });
      toast.success('元素已删除');
      elementApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const openProbe = (locators: UiLocator[], url?: string) => {
    setProbeLocators(locators);
    setProbeResult(null);
    if (url) setProbeUrl(url);
    setProbeOpen(true);
  };

  const handleProbe = async () => {
    if (!probeUrl.trim()) {
      toast.error('请填写待验证的页面地址');
      return;
    }
    if (!probeLocators.length) {
      toast.error('请至少配置一个定位器');
      return;
    }
    setProbing(true);
    try {
      const result = await apiRequest<UiProbeResult>('/ui-elements/probe/', {
        method: 'POST',
        body: {
          url: probeUrl.trim(),
          browser: probeBrowser,
          locators: probeLocators,
        },
      });
      setProbeResult(result);
      const matched = result.results.filter((item) => item.matched).length;
      if (matched) {
        toast.success(`试定位完成：${matched}/${result.results.length} 个候选命中`);
      } else {
        toast.warning('试定位完成：所有候选定位器均未命中');
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '试定位失败');
    } finally {
      setProbing(false);
    }
  };

  const openHealth = (element: UiElement) => {
    setHealthTarget(element);
    setHealthUrl(element.health_url || element.health_detail?.url || '');
    setHealthBrowser((element.health_detail?.browser as BrowserName) ?? 'chromium');
    setHealthResult(null);
    setHealthOpen(true);
  };

  const handleHealthCheck = async () => {
    if (!healthTarget) return;
    if (!healthUrl.trim()) {
      toast.error('请填写元素所在页面地址');
      return;
    }
    setHealthRunning(true);
    try {
      const result = await apiRequest<UiElementHealthResult>(
        `/ui-elements/${healthTarget.id}/health-check/`,
        {
          method: 'POST',
          body: { url: healthUrl.trim(), browser: healthBrowser },
        }
      );
      setHealthResult(result);
      if (result.healthy) {
        toast.success(`巡检通过：第 ${result.detail.matched_index} 个候选命中`);
      } else {
        toast.warning('巡检失败：候选定位器均未命中，元素可能已失效');
      }
      elementApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '巡检失败');
    } finally {
      setHealthRunning(false);
    }
  };

  const openUsages = async (element: UiElement) => {
    setUsageTarget(element);
    setUsages(null);
    setUsageOpen(true);
    setUsageLoading(true);
    try {
      const data = await apiRequest<UiElementUsageList>(
        `/ui-elements/${element.id}/usages/`
      );
      setUsages(data);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '查询引用关系失败');
    } finally {
      setUsageLoading(false);
    }
  };

  if (!selectedId) {
    return (
      <div>
        <PageHeader title="UI 元素库" description="集中维护页面元素与候选定位器" />
        <EmptyState message="请先创建并选择项目" />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="UI 元素库"
        description={`${selected?.name ?? ''} 的页面元素，一个元素可配置多个候选定位器，执行时按顺序回退`}
        actions={
          canWrite ? (
            <Button size="sm" onClick={openCreate}>
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              新建元素
            </Button>
          ) : (
            <span className="text-xs text-slate-400">只读角色：如需编辑请联系管理员开通元素库权限</span>
          )
        }
      />

      <div className="mb-4 flex items-center gap-3">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索元素名称、页面或描述..."
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            className="pl-9"
          />
        </div>
        <select
          value={healthFilter}
          onChange={(event) => setHealthFilter(event.target.value)}
          className="h-9 rounded-md border border-slate-200 bg-white px-2 text-xs text-slate-600 outline-none focus:border-blue-400"
          title="按健康状态筛选，快速定位已失效元素"
        >
          <option value="">全部健康状态</option>
          <option value="broken">仅看已失效</option>
          <option value="healthy">仅看正常</option>
          <option value="unknown">仅看未巡检</option>
        </select>
        <span className="ml-auto text-xs text-slate-400">
          共 {elementApi.data?.count ?? 0} 个元素
        </span>
      </div>

      {elementApi.loading ? (
        <LoadingState />
      ) : elementApi.error ? (
        <ErrorState message={elementApi.error} onRetry={elementApi.refresh} />
      ) : elements.length === 0 ? (
        <EmptyState message="暂无 UI 元素" hint="新建元素后可分配给 UI 用例步骤复用" />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full">
            <thead>
              <tr className="border-b border-slate-100">
                <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">元素</th>
                <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">所属页面</th>
                <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">候选定位器</th>
                <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">命中情况</th>
                <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">健康状态</th>
                <th className="px-5 py-2.5 text-left text-xs font-medium text-slate-500">更新时间</th>
                <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
              </tr>
            </thead>
            <tbody>
              {elements.map((element) => (
                <tr key={element.id} className="border-b border-slate-50 hover:bg-slate-50/60">
                  <td className="px-5 py-3">
                    <div className="flex items-center gap-2">
                      <LocateFixed className="h-4 w-4 text-slate-400" />
                      <div>
                        <div className="text-sm font-medium text-slate-700">{element.name}</div>
                        <div className="text-[11px] text-slate-400">
                          {element.description || '暂无描述'}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td className="px-5 py-3 text-xs text-slate-500">{element.page}</td>
                  <td className="px-5 py-3">
                    <div className="flex flex-col gap-1">
                      <span className="text-xs text-slate-500">
                        {element.locator_count} 个候选 ·{' '}
                        {element.locator_types.map((code) => (
                          <span
                            key={code}
                            className="mr-1 rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600"
                          >
                            {code}
                          </span>
                        ))}
                      </span>
                      <span className="truncate font-mono text-[11px] text-slate-400">
                        {element.locators
                          .slice(0, 2)
                          .map((item) => `${item.type}=${item.value}`)
                          .join('  |  ')}
                      </span>
                    </div>
                  </td>
                  <td className="px-5 py-3">
                    {element.hit_stats?.total ? (
                      <div className="flex flex-col gap-0.5">
                        <span className="text-xs text-slate-600">
                          命中 {element.hit_stats.total} 次
                        </span>
                        {element.hit_stats.fallback ? (
                          <span
                            className={`text-[11px] ${
                              (element.fallback_rate ?? 0) >= 30
                                ? 'text-amber-600'
                                : 'text-slate-400'
                            }`}
                            title="备用候选命中占比，偏高说明主定位器已失效"
                          >
                            备用兜底 {element.hit_stats.fallback} 次（
                            {element.fallback_rate ?? 0}%）
                          </span>
                        ) : (
                          <span className="text-[11px] text-emerald-600">主定位器稳定命中</span>
                        )}
                      </div>
                    ) : (
                      <span className="text-[11px] text-slate-400">暂无执行数据</span>
                    )}
                  </td>
                  <td className="px-5 py-3">
                    <div className="flex flex-col gap-0.5">
                      <span
                        className={`inline-flex w-fit items-center rounded px-1.5 py-0.5 text-[11px] font-medium ${
                          element.health_status === 'healthy'
                            ? 'bg-emerald-50 text-emerald-600'
                            : element.health_status === 'broken'
                              ? 'bg-red-50 text-red-600'
                              : 'bg-slate-100 text-slate-500'
                        }`}
                      >
                        {element.health_status_label ??
                          (element.health_status === 'broken' ? '失效' : '未巡检')}
                      </span>
                      <span className="text-[11px] text-slate-400">
                        {element.health_checked_at
                          ? formatDateTime(element.health_checked_at)
                          : '尚未巡检'}
                      </span>
                    </div>
                  </td>
                  <td className="px-5 py-3 text-xs text-slate-500">
                    {formatDateTime(element.updated_at)}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-0.5">
                      <button
                        type="button"
                        title="试定位"
                        onClick={() => openProbe(element.locators)}
                        className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                      >
                        <Crosshair className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        title="巡检元素健康状态"
                        onClick={() => openHealth(element)}
                        className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-emerald-600"
                      >
                        <Activity className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        title="查看被用例引用的情况"
                        onClick={() => openUsages(element)}
                        className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                      >
                        <Link2 className="h-3.5 w-3.5" />
                      </button>
                      {canWrite && (
                        <>
                          <button
                            type="button"
                            title="编辑元素"
                            onClick={() => openEdit(element)}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            title="删除元素"
                            onClick={() => handleDelete(element)}
                            className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <DataPagination
        page={elementApi.data?.page ?? page}
        pageSize={pageSize}
        total={elementApi.data?.count ?? 0}
        totalPages={elementApi.data?.total_pages ?? 1}
        onPageChange={setPage}
        onPageSizeChange={(size) => {
          setPageSize(size);
          setPage(1);
        }}
      />

      {/* 元素新建/编辑 */}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{editingId ? '编辑 UI 元素' : '新建 UI 元素'}</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">元素名称</label>
                <Input
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                  placeholder="如：登录按钮"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">所属页面</label>
                <Input
                  value={form.page}
                  onChange={(event) => setForm({ ...form, page: event.target.value })}
                  placeholder="如：登录页"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">描述</label>
              <Input
                value={form.description}
                onChange={(event) => setForm({ ...form, description: event.target.value })}
                placeholder="便于团队理解该元素的业务含义"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                巡检地址（可选）
              </label>
              <Input
                value={form.healthUrl}
                onChange={(event) => setForm({ ...form, healthUrl: event.target.value })}
                placeholder="http://127.0.0.1:3000/login，填了才能被定时巡检"
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <div className="flex items-center gap-1">
                  <label className="text-xs font-medium text-slate-600">
                    候选定位器（自上而下回退，首个命中生效）
                  </label>
                  <button
                    type="button"
                    onClick={() => setHelpOpen(true)}
                    title="查看定位器帮助手册"
                    aria-label="查看定位器帮助手册"
                    className="rounded-full text-slate-400 transition-colors hover:text-blue-600"
                  >
                    <HelpCircle className="h-3.5 w-3.5" />
                  </button>
                </div>
                <button
                  type="button"
                  onClick={addLocator}
                  className="flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
                >
                  <Plus className="h-3.5 w-3.5" />
                  添加候选
                </button>
              </div>
              <div className="space-y-2">
                {form.locators.map((locator, index) => (
                  <div key={index} className="flex items-start gap-2">
                    <select
                      value={locator.type}
                      onChange={(event) =>
                        updateLocator(index, {
                          type: event.target.value as UiLocator['type'],
                        })
                      }
                      className="h-9 w-32 shrink-0 rounded-md border border-slate-200 bg-white px-2 text-xs text-slate-600 outline-none focus:border-blue-400"
                    >
                      {LOCATOR_TYPE_OPTIONS.map((option) => (
                        <option key={option.code} value={option.code}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                    <Input
                      value={locator.value}
                      onChange={(event) => updateLocator(index, { value: event.target.value })}
                      placeholder={locatorPlaceholder[locator.type] ?? '定位器值'}
                      className="flex-1"
                    />
                    {locator.type === 'role' && (
                      <Input
                        value={locator.name ?? ''}
                        onChange={(event) => updateLocator(index, { name: event.target.value })}
                        placeholder="可访问名称"
                        className="w-32"
                      />
                    )}
                    <button
                      type="button"
                      title="删除该候选"
                      onClick={() => removeLocator(index)}
                      disabled={form.locators.length <= 1}
                      className="mt-1 rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
              <p className="mt-1.5 text-[11px] text-slate-400">
                提示：优先使用 testid / role，其次 CSS，最后文本定位；多候选可避免页面改版导致定位失效。
              </p>
            </div>

            <div className="flex items-center justify-between border-t border-slate-100 pt-3">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => openProbe(cleanedLocators())}
              >
                <Crosshair className="mr-1.5 h-3.5 w-3.5" />
                试定位
              </Button>
              <div className="flex items-center gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => setOpen(false)}>
                  取消
                </Button>
                <Button type="submit" size="sm" disabled={saving}>
                  {saving ? '保存中...' : '保存'}
                </Button>
              </div>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      {/* 定位器帮助手册 */}
      <Dialog open={helpOpen} onOpenChange={setHelpOpen}>
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>定位器帮助手册</DialogTitle>
          </DialogHeader>
          <div className="max-h-[70vh] space-y-4 overflow-y-auto pr-1 text-[13px] leading-6 text-slate-600">
            <section>
              <h3 className="mb-1 text-sm font-semibold text-slate-800">一、支持的定位器类型</h3>
              <div className="overflow-hidden rounded border border-slate-200">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-slate-100 bg-slate-50 text-left text-slate-500">
                      <th className="px-3 py-1.5">类型</th>
                      <th className="px-3 py-1.5">适用场景</th>
                      <th className="px-3 py-1.5">示例</th>
                    </tr>
                  </thead>
                  <tbody className="text-slate-600">
                    {[
                      ['css', '通用首选，写法简洁、执行最快', '#submit / .login-btn / button[type=submit]'],
                      ['xpath', '需要按文本或层级关系定位时使用', '//button[normalize-space()="登录"]'],
                      ['text', '按可见文本定位，贴近用户视角', '登录 / 忘记密码'],
                      ['role', '按无障碍角色定位，最稳定（可配合可访问名称）', 'role=button + name=登录'],
                      ['placeholder', '输入框占位文案定位', '请输入账号'],
                      ['label', '按表单标签定位关联输入框', '记住密码'],
                      ['testid', '前端已埋 data-testid，最推荐', 'login-submit'],
                      ['title', '按 title 属性定位', '导出报告'],
                      ['alt', '按图片替代文本定位', '用户头像'],
                    ].map(([type, usage, example]) => (
                      <tr key={type} className="border-b border-slate-50 last:border-0">
                        <td className="px-3 py-1.5 font-mono text-[11px] text-blue-600">{type}</td>
                        <td className="px-3 py-1.5">{usage}</td>
                        <td className="px-3 py-1.5 font-mono text-[11px] text-slate-500">{example}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section>
              <h3 className="mb-1 text-sm font-semibold text-slate-800">二、选择优先级</h3>
              <ol className="list-inside list-decimal space-y-0.5">
                <li>
                  <code className="rounded bg-slate-100 px-1 font-mono text-[11px]">testid</code>
                  ：前端专门为测试预留，最稳定，优先争取
                </li>
                <li>
                  <code className="rounded bg-slate-100 px-1 font-mono text-[11px]">role + name</code>
                  ：兼顾可访问性与业务语义，改版不易失效
                </li>
                <li>
                  <code className="rounded bg-slate-100 px-1 font-mono text-[11px]">label</code> /{' '}
                  <code className="rounded bg-slate-100 px-1 font-mono text-[11px]">placeholder</code>
                  ：表单类元素优先
                </li>
                <li>CSS 选择器：避免依赖样式类名（如 Tailwind 原子类），优先用 id、name、type 等语义属性</li>
                <li>文本定位：适合按钮/菜单，但文本改文案就会失效，建议同时保留 CSS 候选</li>
                <li>XPath：兜底手段，避免使用 /html/body/div[3] 这类绝对路径</li>
              </ol>
            </section>

            <section>
              <h3 className="mb-1 text-sm font-semibold text-slate-800">三、多候选回退机制</h3>
              <p>
                一个元素可配置多个候选定位器，执行时自上而下依次尝试，首个命中即生效；
                全部未命中才判定失败。建议至少保留 2 个候选，例如
                <code className="mx-1 rounded bg-slate-100 px-1 font-mono text-[11px]">
                  testid=login-submit
                </code>
                +
                <code className="mx-1 rounded bg-slate-100 px-1 font-mono text-[11px]">
                  css=button[type=submit]
                </code>
                ，前端改版时自动降级，减少用例维护成本。
              </p>
            </section>

            <section>
              <h3 className="mb-1 text-sm font-semibold text-slate-800">四、保存前先试定位</h3>
              <p>
                点击「试定位」，填写被测页面地址（仅支持 http/https），选择浏览器后即可验证每个候选：
                命中数量、是否可见、元素标签与文本都会列出来。建议保留「命中且可见」的那一条，
                命中多条时改用具名属性缩小范围。
              </p>
            </section>

            <section>
              <h3 className="mb-1 text-sm font-semibold text-slate-800">五、常见坑</h3>
              <ul className="list-inside list-disc space-y-0.5">
                <li>动态生成的类名/哈希（如 css-1x2y3z）不要用，每次构建都会变</li>
                <li>同一文本命中多个元素时，优先补 role/name 或 css 缩小范围，避免误点第一个</li>
                <li>弹窗、下拉菜单常被渲染到 body 末尾，定位时不要写死在某个父容器下</li>
                <li>iframe、Shadow DOM 内的元素当前版本不支持直接定位</li>
                <li>需滚动才出现的元素，可配合步骤里的「滚动」或「等待元素状态」使用</li>
              </ul>
            </section>
          </div>
          <div className="flex justify-end">
            <Button variant="outline" size="sm" onClick={() => setHelpOpen(false)}>
              我知道了
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* 试定位 */}
      <Dialog open={probeOpen} onOpenChange={setProbeOpen}>
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>试定位验证</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <label className="mb-1 block text-xs font-medium text-slate-600">页面地址</label>
                <Input
                  value={probeUrl}
                  onChange={(event) => setProbeUrl(event.target.value)}
                  placeholder="http://127.0.0.1:3000/login"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">浏览器</label>
                <select
                  value={probeBrowser}
                  onChange={(event) => setProbeBrowser(event.target.value as BrowserName)}
                  className="h-9 rounded-md border border-slate-200 bg-white px-2 text-xs text-slate-600 outline-none focus:border-blue-400"
                >
                  {BROWSER_OPTIONS.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>
              <Button size="sm" onClick={handleProbe} disabled={probing}>
                {probing ? '验证中...' : '开始验证'}
              </Button>
            </div>

            <div className="rounded-md border border-slate-200 bg-slate-50/60 px-3 py-2 text-[11px] text-slate-500">
              候选定位器：{probeLocators.length} 个
              {probeLocators.length > 0 && (
                <span className="ml-2 font-mono text-slate-400">
                  {probeLocators.map((item) => `${item.type}=${item.value}`).join('  |  ')}
                </span>
              )}
            </div>

            {probeResult && (
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
                  <span>页面标题：{probeResult.title || '（空）'}</span>
                  <span>最终地址：{probeResult.final_url}</span>
                  <span>耗时：{probeResult.elapsed_ms} ms</span>
                </div>
                {probeResult.navigation_error && (
                  <div className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
                    页面打开异常：{probeResult.navigation_error}
                  </div>
                )}
                <div className="overflow-hidden rounded-lg border border-slate-200">
                  <table className="w-full">
                    <thead>
                      <tr className="border-b border-slate-100 bg-slate-50/60">
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">#</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">定位器</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">结果</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">数量</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">元素</th>
                      </tr>
                    </thead>
                    <tbody>
                      {probeResult.results.map((item) => (
                        <tr key={item.index} className="border-b border-slate-50">
                          <td className="px-3 py-2 text-xs text-slate-400">{item.index}</td>
                          <td className="px-3 py-2 font-mono text-[11px] text-slate-600">
                            {item.description}
                          </td>
                          <td className="px-3 py-2">
                            {item.error ? (
                              <span className="text-[11px] text-red-600">{item.error}</span>
                            ) : item.matched ? (
                              <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[11px] font-medium text-emerald-600">
                                命中
                              </span>
                            ) : (
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-500">
                                未命中
                              </span>
                            )}
                          </td>
                          <td className="px-3 py-2 text-xs text-slate-500">{item.count}</td>
                          <td className="px-3 py-2 text-[11px] text-slate-500">
                            {item.tag && <span className="mr-1 font-mono text-slate-600">&lt;{item.tag}&gt;</span>}
                            {item.text}
                            {item.matched && !item.visible && (
                              <span className="ml-2 text-amber-600">（存在但不可见）</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>
      {/* 元素健康巡检 */}
      <Dialog open={healthOpen} onOpenChange={setHealthOpen}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>元素巡检：{healthTarget?.name}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <p className="text-[11px] text-slate-400">
              巡检会在真实浏览器打开页面并逐候选验证定位器，结果写入元素健康状态；
              定时任务会用这里填写的地址做复检。
            </p>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <label className="mb-1 block text-xs font-medium text-slate-600">页面地址</label>
                <Input
                  value={healthUrl}
                  onChange={(event) => setHealthUrl(event.target.value)}
                  placeholder="http://127.0.0.1:3000/login"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">浏览器</label>
                <select
                  value={healthBrowser}
                  onChange={(event) => setHealthBrowser(event.target.value as BrowserName)}
                  className="h-9 rounded-md border border-slate-200 bg-white px-2 text-xs text-slate-600 outline-none focus:border-blue-400"
                >
                  {BROWSER_OPTIONS.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>
              <Button size="sm" onClick={handleHealthCheck} disabled={healthRunning}>
                {healthRunning ? '巡检中...' : '开始巡检'}
              </Button>
            </div>

            {healthResult && (
              <div
                className={`rounded-md border px-3 py-2 text-xs ${
                  healthResult.healthy
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                    : 'border-red-200 bg-red-50 text-red-700'
                }`}
              >
                <div className="font-medium">
                  {healthResult.healthy ? '元素可用' : '元素已失效'}
                </div>
                <div className="mt-1 space-y-0.5 text-[11px]">
                  {healthResult.healthy ? (
                    <div>
                      第 {healthResult.detail.matched_index} 个候选命中，共{' '}
                      {healthResult.detail.matched_count} 个元素匹配
                    </div>
                  ) : (
                    <div>{healthResult.detail.message || '候选定位器均未命中'}</div>
                  )}
                  <div>耗时：{healthResult.detail.elapsed_ms ?? 0} ms</div>
                  {healthResult.detail.navigation_error && (
                    <div>页面打开异常：{healthResult.detail.navigation_error}</div>
                  )}
                </div>
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>

      {/* 引用关系 */}
      <Dialog open={usageOpen} onOpenChange={setUsageOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>引用情况：{usageTarget?.name}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            {usageLoading ? (
              <LoadingState />
            ) : !usages || usages.count === 0 ? (
              <p className="text-xs text-slate-500">该元素暂未被任何用例步骤引用，可安全删除。</p>
            ) : (
              <>
                <p className="text-xs text-slate-500">
                  共被 <span className="font-medium text-slate-700">{usages.count}</span> 处用例步骤引用，
                  删除前需先解除引用。
                </p>
                <div className="max-h-[50vh] overflow-y-auto rounded-lg border border-slate-200">
                  <table className="w-full">
                    <thead>
                      <tr className="border-b border-slate-100 bg-slate-50/60">
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">用例</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">位置</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">步骤</th>
                      </tr>
                    </thead>
                    <tbody>
                      {usages.items.map((item) => (
                        <tr
                          key={`${item.case_id}-${item.field}-${item.index}`}
                          className="border-b border-slate-50 last:border-0"
                        >
                          <td className="px-3 py-2 text-xs text-slate-600">{item.case_name}</td>
                          <td className="px-3 py-2 text-[11px] text-slate-500">
                            {item.field_label} · 第 {item.index} 步
                          </td>
                          <td className="px-3 py-2 text-[11px] text-slate-500">
                            {item.step_name || '-'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
