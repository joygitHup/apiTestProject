'use client';

import { useMemo, useState, useEffect } from 'react';
import {
  Plus,
  Search,
  Play,
  ChevronDown,
  ChevronRight,
  GripVertical,
  Trash2,
  Loader2,
  Pencil,
  Copy,
  Power,
  X,
  HelpCircle,
  Zap,
} from 'lucide-react';
import { toast } from 'sonner';

import { EmptyState, ErrorState, LoadingState } from '@/components/data-state';
import { DataPagination } from '@/components/data-pagination';
import { useConfirm } from '@/components/confirm-provider';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { useProjects } from '@/components/project-provider';
import {
  TARGET_ACTIONS,
  UiStepsEditor,
  describeUiStep,
  emptyUiStep,
} from '@/components/ui-steps-editor';
import { useApi } from '@/hooks/use-api';
import { useDebouncedValue } from '@/hooks/use-debounced-value';
import { useCapability } from '@/lib/capability';
import { readUrlParams, writeUrlParams } from '@/hooks/use-url-filters';
import { apiRequest, type Paginated } from '@/lib/api';
import { formatRelative, runStatusMap } from '@/lib/format';
import type {
  ApiDefinition,
  AstStep,
  BrowserName,
  DataSet,
  Environment,
  HttpMethod,
  TestCase,
  UiDryRunResult,
  UiElement,
  UiStep,
} from '@/lib/types';

const BROWSER_OPTIONS: Array<{ value: BrowserName; label: string }> = [
  { value: 'chromium', label: 'Chromium' },
  { value: 'firefox', label: 'Firefox' },
  { value: 'webkit', label: 'WebKit' },
];

const KIND_TABS: Array<{ value: 'all' | 'api' | 'ui'; label: string }> = [
  { value: 'all', label: '全部用例' },
  { value: 'api', label: '接口用例' },
  { value: 'ui', label: 'UI 用例' },
];

const priorityColors: Record<string, string> = {
  P0: 'bg-red-100 text-red-700',
  P1: 'bg-amber-100 text-amber-700',
  P2: 'bg-blue-100 text-blue-700',
  P3: 'bg-slate-100 text-slate-600',
};

const methodOptions: HttpMethod[] = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'];

interface ExtraAssertionForm {
  type: 'jsonpath' | 'header' | 'response_time' | 'json_schema' | 'regex' | 'xpath';
  expr: string;
  op: string;
  expected: string;
  /** 期望值为空时跳过（对应引擎的 skip_if_empty） */
  skipIfEmpty?: boolean;
}

interface ExtractForm {
  name: string;
  source: 'body' | 'header' | 'status_code';
  expr: string;
}

interface StepForm {
  name: string;
  apiId: string;
  method: HttpMethod;
  path: string;
  headers: string;
  params: string;
  body: string;
  expectedStatus: string;
  expectedContains: string;
  /** 期望错误文案（按数据行取值，空则跳过校验，用于正/反向行共用断言） */
  expectedMessage: string;
  assertions: ExtraAssertionForm[];
  extracts: ExtractForm[];
  waitBefore: string;
  retry: string;
  repeat: string;
  when: string;
  /** 原始步骤，保存时保留表单未覆盖的字段 */
  raw?: AstStep;
}

const emptyStep = (): StepForm => ({
  name: '',
  apiId: '',
  method: 'GET',
  path: '',
  headers: '',
  params: '',
  body: '',
  expectedStatus: '200',
  expectedContains: '',
  expectedMessage: '',
  assertions: [],
  extracts: [],
  waitBefore: '',
  retry: '',
  repeat: '',
  when: '',
});

const assertionTypeLabels: Record<ExtraAssertionForm['type'], string> = {
  jsonpath: 'JSONPath',
  header: '响应头',
  response_time: '响应时间(ms)',
  json_schema: 'JSON Schema',
  regex: '正则匹配',
  xpath: 'XPath',
};

const operatorOptions = ['eq', 'ne', 'contains', 'gt', 'gte', 'lt', 'lte', 'in', 'not_in'];

/** UI 步骤提交前清理：补齐默认值、校验必填项，避免后端校验失败。 */
function buildUiSteps(steps: UiStep[]): UiStep[] {
  return steps.map((step, index) => {
    if (step.action === 'goto' && !(step.path || step.url)) {
      throw new Error(`第 ${index + 1} 步需要页面路径`);
    }
    if (step.action === 'wait' && !step.ms) {
      throw new Error(`第 ${index + 1} 步需要等待时长`);
    }
    if (step.action === 'press' && !step.key) {
      throw new Error(`第 ${index + 1} 步需要按键`);
    }
    if (step.action === 'fill' && (step.value === undefined || step.value === '')) {
      throw new Error(`第 ${index + 1} 步需要填写输入值`);
    }
    const next: UiStep = { ...step, name: step.name?.trim() || `步骤${index + 1}` };
    const assertType = step.assert?.type ?? '';
    const needsTarget =
      TARGET_ACTIONS.has(step.action) ||
      (step.action === 'expect' && !['url', 'title'].includes(assertType));
    if (needsTarget) {
      const target = step.target ?? {};
      if (target.element_id) {
        next.target = { element_id: Number(target.element_id) };
      } else {
        const locator = target.locator ?? target.locators?.[0];
        if (!locator || !String(locator.value ?? '').trim()) {
          throw new Error(`第 ${index + 1} 步需要选择目标元素或填写定位器`);
        }
        next.target = {
          locator: { ...locator, value: String(locator.value).trim() },
        };
      }
    } else {
      delete next.target;
    }
    if (step.action === 'expect') {
      const assertion = step.assert ?? { type: 'visible' };
      const expected = assertion.expected;
      const numeric =
        typeof expected === 'string' && /^-?\d+$/.test(expected.trim());
      const cleanAssert: Record<string, unknown> = { ...assertion };
      if (expected === undefined || expected === '') {
        delete cleanAssert.expected;
      } else if (numeric) {
        cleanAssert.expected = Number(expected);
      }
      if (assertion.type !== 'attribute') delete cleanAssert.name;
      next.assert = cleanAssert as unknown as UiStep['assert'];
    }
    const record = next as unknown as Record<string, unknown>;
    Object.keys(record).forEach((key) => {
      if (record[key] === undefined || record[key] === '') delete record[key];
    });
    return next;
  });
}

const emptyForm = {
  name: '',
  module: '默认模块',
  priority: 'P1',
  tags: '',
  description: '',
};

export default function TestCasesPage() {
  const { selectedId, selected } = useProjects();
  const can = useCapability();
  const canWrite = can('case:write');
  const [searchInput, setSearchInput] = useState('');
  // 查询用防抖值，避免每次按键都重建请求
  const search = useDebouncedValue(searchInput.trim());
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const confirm = useConfirm();
  const [expanded, setExpanded] = useState<number | null>(null);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [mode, setMode] = useState<'ast' | 'code'>('ast');
  const [codeText, setCodeText] = useState('');
  const [dataDriven, setDataDriven] = useState(false);
  const [dataSetId, setDataSetId] = useState('');
  const [form, setForm] = useState(emptyForm);
  const [steps, setSteps] = useState<StepForm[]>([emptyStep()]);
  const [setupText, setSetupText] = useState('');
  const [teardownText, setTeardownText] = useState('');
  const [runCase, setRunCase] = useState<TestCase | null>(null);
  const [runEnvId, setRunEnvId] = useState('');
  const [running, setRunning] = useState(false);
  // 步骤试运行：同步跑一遍 UI 步骤，不用等整条套件执行
  const [dryRunCase, setDryRunCase] = useState<TestCase | null>(null);
  const [dryRunEnvId, setDryRunEnvId] = useState('');
  const [dryRunBrowser, setDryRunBrowser] = useState<BrowserName>('chromium');
  const [dryRunning, setDryRunning] = useState(false);
  const [dryRunResult, setDryRunResult] = useState<UiDryRunResult | null>(null);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [bulkDeleting, setBulkDeleting] = useState(false);
  const [apiFilter, setApiFilter] = useState<number | null>(null);
  const [kindFilter, setKindFilter] = useState<'all' | 'api' | 'ui'>('all');
  const [kind, setKind] = useState<'api' | 'ui'>('api');
  const [uiSteps, setUiSteps] = useState<UiStep[]>([emptyUiStep()]);
  const [uiBrowsers, setUiBrowsers] = useState<BrowserName[]>([
    'chromium',
    'firefox',
    'webkit',
  ]);

  const query = useMemo(() => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (selectedId) params.set('project', String(selectedId));
    if (search) params.set('search', search);
    if (apiFilter) params.set('api_id', String(apiFilter));
    if (kindFilter !== 'all') params.set('kind', kindFilter);
    return `/testcases/?${params.toString()}`;
  }, [selectedId, page, pageSize, search, apiFilter, kindFilter]);

  const caseApi = useApi<Paginated<TestCase>>(selectedId ? query : null);
  // 命名辅助：项目内全部用例（用于重名与同接口用例提示）
  const allCaseApi = useApi<Paginated<TestCase>>(
    selectedId ? `/testcases/?project=${selectedId}&page_size=200` : null
  );
  const apiList = useApi<Paginated<ApiDefinition>>(
    selectedId ? `/apis/?project=${selectedId}&page_size=200` : null
  );
  const envList = useApi<Paginated<Environment>>(
    selectedId ? `/environments/?project=${selectedId}&page_size=100` : null
  );
  const datasetList = useApi<Paginated<DataSet>>(
    selectedId ? `/datasets/?project=${selectedId}&page_size=200` : null
  );
  // UI 元素库：UI 用例步骤可从元素库选择目标
  const uiElementList = useApi<Paginated<UiElement>>(
    selectedId ? `/ui-elements/?project=${selectedId}&page_size=200` : null
  );
  const uiElements = uiElementList.data?.results ?? [];
  const cases = caseApi.data?.results ?? [];
  const allCases = allCaseApi.data?.results ?? [];
  const apis = apiList.data?.results ?? [];
  const environments = envList.data?.results ?? [];
  const datasets = datasetList.data?.results ?? [];
  const activeDataset = datasets.find((item) => String(item.id) === dataSetId);

  // 命名辅助：重名检测与同接口已有用例（用于区分同接口的多条用例）
  const formApiId = steps[0]?.apiId ? Number(steps[0].apiId) : null;
  const sameApiCases = formApiId
    ? allCases.filter((item) => item.primary_api?.id === formApiId && item.id !== editingId)
    : [];
  const duplicateCase = form.name.trim()
    ? allCases.find(
        (item) => item.name.trim() === form.name.trim() && item.id !== editingId
      )
    : undefined;

  const updateStep = (index: number, patch: Partial<StepForm>) => {
    setSteps((prev) => prev.map((step, i) => (i === index ? { ...step, ...patch } : step)));
  };

  // 筛选与分页写入 URL，刷新或分享链接后可恢复
  useEffect(() => {
    // 搜索条件变化后回到第一页
    setPage(1);
  }, [search]);

  useEffect(() => {
    const params = readUrlParams(['search', 'page', 'page_size', 'api_id', 'kind']);
    if (params.search) setSearchInput(params.search);
    if (params.page) setPage(Number(params.page));
    if (params.page_size) setPageSize(Number(params.page_size));
    if (params.api_id) setApiFilter(Number(params.api_id));
    if (params.kind === 'api' || params.kind === 'ui') setKindFilter(params.kind);
  }, []);

  useEffect(() => {
    writeUrlParams({
      search,
      page: page > 1 ? page : '',
      page_size: pageSize,
      api_id: apiFilter ? apiFilter : '',
      kind: kindFilter === 'all' ? '' : kindFilter,
    });
  }, [search, page, pageSize, apiFilter, kindFilter]);

  const openCreate = (nextKind: 'api' | 'ui' = 'api') => {
    setEditingId(null);
    setKind(nextKind);
    setForm(emptyForm);
    setSteps([emptyStep()]);
    setUiSteps([emptyUiStep()]);
    setUiBrowsers(['chromium', 'firefox', 'webkit']);
    setSetupText('');
    setTeardownText('');
    setMode('ast');
    setCodeText('');
    setDataDriven(false);
    setDataSetId('');
    setOpen(true);
  };

  const openEdit = (item: TestCase) => {
    setEditingId(item.id);
    setKind(item.kind ?? 'api');
    setUiSteps(
      item.kind === 'ui' && item.steps.length > 0
        ? (item.steps as unknown as UiStep[])
        : [emptyUiStep()]
    );
    setUiBrowsers(
      item.kind === 'ui' && item.ui_config?.browsers?.length
        ? item.ui_config.browsers
        : ['chromium', 'firefox', 'webkit']
    );
    setForm({
      name: item.name,
      module: item.module,
      priority: item.priority,
      tags: item.tags.join(', '),
      description: item.description,
    });
    setMode(item.mode);
    setCodeText(item.code ?? '');
    setDataDriven(Boolean(item.data_driven));
    setDataSetId(item.data_set ? String(item.data_set) : '');
    setSetupText(
      item.setup_steps?.length ? JSON.stringify(item.setup_steps, null, 2) : ''
    );
    setTeardownText(
      item.teardown_steps?.length ? JSON.stringify(item.teardown_steps, null, 2) : ''
    );
    setSteps(
      item.steps.length === 0
        ? [emptyStep()]
        : item.steps.map((step, index) => ({
            name: step.name ?? `步骤${index + 1}`,
            apiId: step.api_id ? String(step.api_id) : '',
            method: step.method ?? 'GET',
            path: step.path ?? '',
            headers:
              step.headers && Object.keys(step.headers).length
                ? JSON.stringify(step.headers, null, 2)
                : '',
            params:
              step.params && Object.keys(step.params).length
                ? JSON.stringify(step.params, null, 2)
                : '',
            body: step.json === undefined ? '' : JSON.stringify(step.json, null, 2),
            expectedStatus: String(
              (step.assertions?.find((assertion) => assertion.type === 'status_code')
                ?.expected as number | undefined) ?? 200
            ),
            expectedContains: String(
              step.assertions?.find(
                (assertion) => assertion.type === 'contains' && !assertion.skip_if_empty
              )?.expected ?? ''
            ),
            expectedMessage: (() => {
              // 错误文案断言：响应体 $.message 上的可跳过断言（兼容历史 jsonpath 写法）
              const target = step.assertions?.find(
                (assertion) =>
                  assertion.skip_if_empty &&
                  (assertion.type === 'contains' ||
                    (assertion.type === 'jsonpath' && String(assertion.expr ?? '') === '$.message'))
              );
              return String(target?.expected ?? '');
            })(),
            assertions: (step.assertions ?? [])
              .filter(
                (assertion) =>
                  [
                    'jsonpath',
                    'header',
                    'response_time',
                    'json_schema',
                    'regex',
                    'xpath',
                  ].includes(assertion.type) &&
                  // 错误文案断言由独立输入框维护，避免重复渲染丢失 skip_if_empty
                  !(
                    assertion.skip_if_empty &&
                    assertion.type === 'jsonpath' &&
                    String(assertion.expr ?? '') === '$.message'
                  )
              )
              .map((assertion) => ({
                type: assertion.type as ExtraAssertionForm['type'],
                expr: String(assertion.expr ?? ''),
                op: assertion.op ?? 'eq',
                expected:
                  assertion.type === 'json_schema'
                    ? JSON.stringify(assertion.schema ?? {})
                    : assertion.expected === undefined
                      ? ''
                      : String(assertion.expected),
                skipIfEmpty: Boolean(assertion.skip_if_empty),
              })),
            extracts: (step.extract ?? []).map((rule) => ({
              name: rule.name,
              source: (rule.source as ExtractForm['source']) ?? 'body',
              expr: rule.expr ?? '',
            })),
            waitBefore: step.wait_before ? String(step.wait_before) : '',
            retry: step.retry ? String(step.retry) : '',
            repeat: step.repeat ? String(step.repeat) : '',
            when: step.when ?? '',
            raw: step,
          }))
    );
    setOpen(true);
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedId) return;
    setSaving(true);
    try {
      let payloadSteps: AstStep[] = [];
      let uiPayloadSteps: UiStep[] = [];
      if (mode === 'ast') {
        if (kind === 'ui') {
          uiPayloadSteps = buildUiSteps(uiSteps);
        } else {
        payloadSteps = steps.map((step, index) => {
          let jsonBody: unknown;
          if (step.body.trim()) {
            try {
              jsonBody = JSON.parse(step.body);
            } catch {
              throw new Error(`第 ${index + 1} 步请求体不是合法 JSON`);
            }
          }
          const apiItem = apis.find((item) => String(item.id) === step.apiId);
          const statusRaw = step.expectedStatus.trim() || '200';
          const expectedStatus = /^-?\d+$/.test(statusRaw) ? Number(statusRaw) : statusRaw;
          const toValue = (raw: string) =>
            /^-?\d+(\.\d+)?$/.test(raw) ? Number(raw) : raw;
          const extraAssertions = step.assertions.map((item) => {
            if (item.type === 'json_schema') {
              let schema: Record<string, unknown>;
              try {
                schema = JSON.parse(item.expected.trim() || '{}');
              } catch {
                throw new Error(`第 ${index + 1} 步 JSON Schema 不是合法 JSON`);
              }
              return { type: 'json_schema' as const, schema };
            }
            if (!item.expr.trim()) {
              throw new Error(
                `第 ${index + 1} 步的「${assertionTypeLabels[item.type]}」断言缺少表达式`
              );
            }
            if (item.type === 'regex') {
              return { type: 'regex' as const, pattern: item.expr.trim() };
            }
            if (item.type === 'xpath') {
              return {
                type: 'xpath' as const,
                expr: item.expr.trim(),
                op: item.op || 'eq',
                expected: toValue(item.expected.trim()),
              };
            }
            return {
              type: item.type,
              op: item.op || 'eq',
              expected: toValue(item.expected.trim()),
              ...(item.skipIfEmpty ? { skip_if_empty: true } : {}),
              ...(item.type === 'header'
                ? { name: item.expr.trim() }
                : item.type === 'jsonpath'
                  ? { expr: item.expr.trim() }
                  : {}),
            };
          });
          const extracts = step.extracts.map((item, ruleIndex) => {
            if (!item.name.trim()) {
              throw new Error(`第 ${index + 1} 步第 ${ruleIndex + 1} 个变量提取缺少变量名`);
            }
            if (item.source !== 'status_code' && !item.expr.trim()) {
              throw new Error(`第 ${index + 1} 步变量「${item.name}」缺少提取表达式`);
            }
            return { name: item.name.trim(), source: item.source, expr: item.expr.trim() };
          });
          const parseObjectField = (
            text: string,
            label: string
          ): Record<string, string> | undefined => {
            if (!text.trim()) return undefined;
            let parsed: unknown;
            try {
              parsed = JSON.parse(text);
            } catch {
              throw new Error(`第 ${index + 1} 步${label}不是合法 JSON`);
            }
            if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
              throw new Error(`第 ${index + 1} 步${label}需为 JSON 对象`);
            }
            return parsed as Record<string, string>;
          };
          const headersValue = parseObjectField(step.headers, '请求头');
          const paramsValue = parseObjectField(step.params, '查询参数');

          // 以原始步骤为底，仅覆盖表单可见字段，避免保存时丢掉 headers/params 等未在表单中的键
          const merged: AstStep = { ...(step.raw ?? {}) };
          merged.name = step.name || `步骤${index + 1}`;
          merged.method = step.method;
          merged.path = step.path || apiItem?.path || '';
          if (apiItem) merged.api_id = apiItem.id;
          else delete merged.api_id;

          if (jsonBody !== undefined) merged.json = jsonBody;
          else delete merged.json;
          if (headersValue) merged.headers = headersValue;
          else delete merged.headers;
          if (paramsValue) merged.params = paramsValue;
          else delete merged.params;

          merged.assertions = [
            {
              type: 'status_code' as const,
              op: 'eq',
              expected: expectedStatus,
            },
            ...(step.expectedContains.trim()
              ? [
                  {
                    type: 'contains' as const,
                    op: 'contains',
                    expected: step.expectedContains.trim(),
                  },
                ]
              : []),
            ...(step.expectedMessage.trim()
              ? [
                  {
                    type: 'jsonpath' as const,
                    expr: '$.message',
                    op: 'contains',
                    expected: step.expectedMessage.trim(),
                    skip_if_empty: true,
                  },
                ]
              : []),
            ...extraAssertions,
          ];

          if (extracts.length > 0) merged.extract = extracts;
          else delete merged.extract;
          if (step.waitBefore.trim()) merged.wait_before = Number(step.waitBefore);
          else delete merged.wait_before;
          if (step.retry.trim()) merged.retry = Number(step.retry);
          else delete merged.retry;
          if (step.repeat.trim()) merged.repeat = Number(step.repeat);
          else delete merged.repeat;
          if (step.when.trim()) merged.when = step.when.trim();
          else delete merged.when;
          return merged;
        });
        }
      }
      const parseStepJson = (text: string, label: string): AstStep[] => {
        if (!text.trim()) return [];
        let parsed: unknown;
        try {
          parsed = JSON.parse(text);
        } catch {
          throw new Error(`${label}不是合法 JSON`);
        }
        if (!Array.isArray(parsed)) {
          throw new Error(`${label}需为 JSON 数组`);
        }
        return parsed as AstStep[];
      };
      const setupSteps = mode === 'ast' ? parseStepJson(setupText, '前置步骤') : [];
      const teardownSteps = mode === 'ast' ? parseStepJson(teardownText, '后置步骤') : [];
      const body = {
        name: form.name,
        module: form.module,
        priority: form.priority,
        tags: form.tags
          .split(',')
          .map((tag) => tag.trim())
          .filter(Boolean),
        description: form.description,
        kind,
        mode,
        steps: kind === 'ui' ? uiPayloadSteps : payloadSteps,
        setup_steps: setupSteps,
        teardown_steps: teardownSteps,
        code: mode === 'code' ? codeText : '',
        data_driven: dataDriven,
        data_set: dataDriven && dataSetId ? Number(dataSetId) : null,
        ui_config: kind === 'ui' ? { browsers: uiBrowsers } : {},
      };
      if (dataDriven && !dataSetId) {
        throw new Error('开启数据驱动后必须选择数据集');
      }
      if (editingId) {
        await apiRequest(`/testcases/${editingId}/`, { method: 'PATCH', body });
        toast.success('用例已更新');
      } else {
        await apiRequest('/testcases/', {
          method: 'POST',
          body: { ...body, project: selectedId, variables: {} },
        });
        toast.success('用例创建成功');
      }
      setOpen(false);
      setForm(emptyForm);
      setSteps([emptyStep()]);
      setUiSteps([emptyUiStep()]);
      setSetupText('');
      setTeardownText('');
      setDataDriven(false);
      setDataSetId('');
      caseApi.refresh();
      allCaseApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (item: TestCase) => {
    const confirmed = await confirm({
      title: '删除测试用例',
      description: `确认删除用例「${item.name}」？`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/testcases/${item.id}/`, { method: 'DELETE' });
      toast.success('用例已删除');
      if (expanded === item.id) setExpanded(null);
      caseApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const handleDuplicate = async (item: TestCase) => {
    try {
      await apiRequest(`/testcases/${item.id}/duplicate/`, { method: 'POST' });
      toast.success('用例已复制');
      caseApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '复制失败');
    }
  };

  const handleToggleStatus = async (item: TestCase) => {
    try {
      await apiRequest(`/testcases/${item.id}/`, {
        method: 'PATCH',
        body: { status: item.status === 'active' ? 'disabled' : 'active' },
      });
      toast.success(item.status === 'active' ? '用例已禁用' : '用例已启用');
      caseApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '更新失败');
    }
  };

  const handleRun = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!runCase || !runEnvId) return;
    setRunning(true);
    try {
      const result = await apiRequest<{ run_no: string; run_id: number }>(
        `/testcases/${runCase.id}/run/`,
        { method: 'POST', body: { environment: Number(runEnvId) } }
      );
      toast.success(`已触发执行 ${result.run_no}`);
      setRunCase(null);
      setRunEnvId('');
      caseApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '执行失败');
    } finally {
      setRunning(false);
    }
  };

  const handleDryRun = async () => {
    if (!dryRunCase) return;
    setDryRunning(true);
    setDryRunResult(null);
    try {
      const result = await apiRequest<UiDryRunResult>(
        `/testcases/${dryRunCase.id}/dry-run/`,
        {
          method: 'POST',
          body: {
            browser: dryRunBrowser,
            ...(dryRunEnvId ? { environment: Number(dryRunEnvId) } : {}),
          },
        }
      );
      setDryRunResult(result);
      if (result.passed) {
        toast.success(`试运行通过（${result.elapsed_ms} ms）`);
      } else {
        toast.error(result.message ? `试运行失败：${result.message.slice(0, 100)}` : '试运行失败');
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '试运行失败');
    } finally {
      setDryRunning(false);
    }
  };

  const handleBulkDelete = async () => {
    if (selectedIds.length === 0) return;
    const confirmed = await confirm({
      title: '批量删除用例',
      description: `确认删除选中的 ${selectedIds.length} 个用例？删除后不可恢复。`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    setBulkDeleting(true);
    try {
      const result = await apiRequest<{ deleted: number; skipped: number }>(
        '/testcases/bulk-delete/',
        { method: 'POST', body: { ids: selectedIds } }
      );
      toast.success(
        `已删除 ${result.deleted} 个${result.skipped ? `，跳过 ${result.skipped} 个` : ''}`
      );
      setSelectedIds([]);
      setExpanded(null);
      caseApi.refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '批量删除失败');
    } finally {
      setBulkDeleting(false);
    }
  };

  if (!selectedId) {
    return (
      <div>
        <PageHeader title="用例编排" description="步骤式编排测试用例，支持变量传递与断言配置" />
        <EmptyState message="请先创建并选择项目" />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="用例编排"
        description={`${selected?.name ?? ''} 的测试用例，JSON AST 编排并可直接执行`}
        actions={
          canWrite ? (
            // 只保留一个入口：按当前标签页预选用例类型，类型仍可在弹窗内切换
            <Button
              size="sm"
              onClick={() => openCreate(kindFilter === 'ui' ? 'ui' : 'api')}
            >
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              {kindFilter === 'ui'
                ? '新建 UI 用例'
                : kindFilter === 'api'
                  ? '新建接口用例'
                  : '新建用例'}
            </Button>
          ) : (
            <span className="text-xs text-slate-400">只读角色不可编辑用例</span>
          )
        }
      />

      <div className="mb-3 flex items-center gap-1 rounded-lg border border-slate-200 bg-white p-1 w-fit">
        {KIND_TABS.map((tab) => (
          <button
            key={tab.value}
            type="button"
            onClick={() => {
              setKindFilter(tab.value);
              setPage(1);
              setSelectedIds([]);
            }}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              kindFilter === tab.value
                ? 'bg-blue-600 text-white'
                : 'text-slate-500 hover:bg-slate-100 hover:text-slate-700'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div className="mb-4 flex items-center gap-3">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索用例名称或模块..."
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            className="pl-9"
          />
        </div>
        {apiFilter && (
          <span className="inline-flex items-center gap-1.5 rounded-md border border-blue-200 bg-blue-50 px-2 py-1 text-[11px] text-blue-700">
            <span className="font-mono">
              {apis.find((api) => api.id === apiFilter)?.method}{' '}
              {apis.find((api) => api.id === apiFilter)?.path ?? `接口 #${apiFilter}`}
            </span>
            的用例
            <button
              type="button"
              title="清除接口筛选"
              onClick={() => {
                setApiFilter(null);
                setPage(1);
              }}
              className="text-blue-400 hover:text-blue-700"
            >
              <X className="h-3 w-3" />
            </button>
          </span>
        )}
        {selectedIds.length > 0 && (
          <Button
            variant="outline"
            size="sm"
            className="text-red-600 hover:bg-red-50 hover:text-red-700"
            onClick={handleBulkDelete}
            disabled={bulkDeleting}
          >
            <Trash2 className="mr-1.5 h-3.5 w-3.5" />
            批量删除（{selectedIds.length}）
          </Button>
        )}
        <span className="ml-auto text-xs text-slate-400">共 {caseApi.data?.count ?? 0} 个用例</span>
      </div>

      {caseApi.loading ? (
        <LoadingState />
      ) : caseApi.error ? (
        <ErrorState message={caseApi.error} onRetry={caseApi.refresh} />
      ) : cases.length === 0 ? (
        <EmptyState message="暂无测试用例" hint="点击右上角新建用例" />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full">
            <thead>
              <tr className="border-b border-slate-100">
                <th className="w-16 px-3 py-2.5">
                  <input
                    type="checkbox"
                    className="h-3.5 w-3.5 align-middle"
                    checked={
                      cases.length > 0 && cases.every((item) => selectedIds.includes(item.id))
                    }
                    onChange={(event) =>
                      setSelectedIds(event.target.checked ? cases.map((item) => item.id) : [])
                    }
                  />
                </th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">用例名称</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">关联接口</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">模块</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">步骤</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">优先级</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">状态</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">最近执行</th>
                <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-500">通过率</th>
                <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-500">操作</th>
              </tr>
            </thead>
            <tbody>
              {cases.map((item) => {
                const status = item.last_status
                  ? runStatusMap[item.last_status as keyof typeof runStatusMap]
                  : null;
                return (
                  <tr key={item.id} className="border-b border-slate-50 hover:bg-slate-50/50">
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          className="h-3.5 w-3.5"
                          checked={selectedIds.includes(item.id)}
                          onChange={() =>
                            setSelectedIds((prev) =>
                              prev.includes(item.id)
                                ? prev.filter((id) => id !== item.id)
                                : [...prev, item.id]
                            )
                          }
                        />
                        <button
                          type="button"
                          onClick={() => setExpanded(expanded === item.id ? null : item.id)}
                          className="rounded p-0.5 text-slate-400 hover:text-slate-600"
                        >
                          {expanded === item.id ? (
                            <ChevronDown className="h-4 w-4" />
                          ) : (
                            <ChevronRight className="h-4 w-4" />
                          )}
                        </button>
                      </div>
                    </td>
                    <td className="px-4 py-2.5">
                      <div className="text-sm font-medium text-slate-700">{item.name}</div>
                      <div className="mt-0.5 flex gap-1">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] ${
                            item.kind === 'ui'
                              ? 'bg-emerald-50 text-emerald-600'
                              : 'bg-slate-100 text-slate-500'
                          }`}
                        >
                          {item.kind === 'ui' ? 'UI' : '接口'}
                        </span>
                        <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] text-blue-600">
                          {item.mode === 'code' ? '代码模式' : 'AST'}
                        </span>
                        {item.kind === 'ui' &&
                          item.ui_config?.browsers?.length && (
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                              {item.ui_config.browsers.join('/')}
                            </span>
                          )}
                        {item.tags.map((tag) => (
                          <span key={tag} className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                            {tag}
                          </span>
                        ))}
                      </div>
                      {expanded === item.id && (
                        <div className="mt-3 space-y-2 border-l-2 border-blue-100 pl-3">
                          {item.steps.length === 0 ? (
                            <p className="text-xs text-slate-400">暂未配置步骤</p>
                          ) : item.kind === 'ui' ? (
                            (item.steps as unknown as UiStep[]).map((step, index) => (
                              <div key={index} className="flex items-center gap-2 text-xs">
                                <GripVertical className="h-3 w-3 text-slate-300" />
                                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-emerald-100 text-[10px] font-medium text-emerald-700">
                                  {index + 1}
                                </span>
                                <span className="font-mono text-[11px] text-slate-500">
                                  {step.action}
                                </span>
                                <span className="text-slate-600">
                                  {describeUiStep(step, uiElements)}
                                </span>
                              </div>
                            ))
                          ) : (
                            item.steps.map((step, index) => (
                              <div key={index} className="flex items-center gap-2 text-xs">
                                <GripVertical className="h-3 w-3 text-slate-300" />
                                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-blue-100 text-[10px] font-medium text-blue-700">
                                  {index + 1}
                                </span>
                                <span className="font-mono text-[11px] text-slate-500">
                                  {step.method ?? 'GET'}
                                </span>
                                <span className="font-mono text-[11px] text-slate-600">
                                  {step.path || `接口 #${step.api_id ?? '-'}`}
                                </span>
                                <span className="text-slate-400">{step.name}</span>
                              </div>
                            ))
                          )}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">{item.module}</td>
                    <td className="max-w-[220px] px-4 py-2.5">
                      {item.primary_api ? (
                        <button
                          type="button"
                          title={`${item.primary_api.method} ${item.primary_api.path} · 点击只看该接口的用例`}
                          onClick={() => {
                            setApiFilter(item.primary_api!.id);
                            setPage(1);
                          }}
                          className="w-full text-left"
                        >
                          <span className="block font-mono text-[11px] text-slate-600 hover:text-blue-600">
                            <span className="mr-1 font-bold text-slate-400">
                              {item.primary_api.method}
                            </span>
                            <span className="truncate">{item.primary_api.path}</span>
                          </span>
                          <span className="block truncate text-[10px] text-slate-400">
                            {item.primary_api.name}
                          </span>
                        </button>
                      ) : (
                        <span className="text-[11px] text-slate-300">未关联</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">{item.step_count}</td>
                    <td className="px-4 py-2.5">
                      <span className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${priorityColors[item.priority]}`}>
                        {item.priority}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      {item.status === 'active' ? (
                        <StatusBadge variant="success">启用</StatusBadge>
                      ) : (
                        <StatusBadge variant="default">禁用</StatusBadge>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">
                      <div>{formatRelative(item.last_run_at)}</div>
                      {status && (
                        <span className="text-[11px] text-slate-400">{status.label}</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-600">
                      {item.last_pass_rate === null || item.last_pass_rate === undefined
                        ? '-'
                        : `${item.last_pass_rate}%`}
                    </td>
                    <td className="px-4 py-2.5">
                      <div className="flex items-center justify-end gap-0.5">
                        <button
                          type="button"
                          onClick={() => {
                            setRunCase(item);
                            setRunEnvId(environments[0] ? String(environments[0].id) : '');
                          }}
                          className="flex items-center gap-1 rounded px-2 py-1 text-xs font-medium text-blue-600 hover:bg-blue-50"
                        >
                          <Play className="h-3 w-3" />
                          执行
                        </button>
                        {item.kind === 'ui' && (
                          <button
                            type="button"
                            title="步骤试运行（不进排队）"
                            onClick={() => {
                              setDryRunCase(item);
                              setDryRunResult(null);
                              setDryRunEnvId(environments[0] ? String(environments[0].id) : '');
                              setDryRunBrowser(item.ui_config?.browsers?.[0] ?? 'chromium');
                            }}
                            className="rounded p-1 text-slate-400 hover:bg-emerald-50 hover:text-emerald-600"
                          >
                            <Zap className="h-3.5 w-3.5" />
                          </button>
                        )}
                        <button
                          type="button"
                          title="编辑用例"
                          onClick={() => openEdit(item)}
                          className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          title="复制用例"
                          onClick={() => handleDuplicate(item)}
                          className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                        >
                          <Copy className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          title={item.status === 'active' ? '禁用用例' : '启用用例'}
                          onClick={() => handleToggleStatus(item)}
                          className="rounded p-1 text-slate-400 hover:bg-amber-50 hover:text-amber-600"
                        >
                          <Power className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          title="删除用例"
                          onClick={() => handleDelete(item)}
                          className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="px-4 pb-3">
            <DataPagination
              page={caseApi.data?.page ?? page}
              pageSize={caseApi.data?.page_size ?? pageSize}
              total={caseApi.data?.count ?? 0}
              totalPages={caseApi.data?.total_pages ?? 1}
              onPageChange={(next) => {
                setPage(next);
                setSelectedIds([]);
              }}
              onPageSizeChange={(size) => {
                setPageSize(size);
                setPage(1);
              }}
              className="mt-0 rounded-none border-0 border-t border-slate-100 px-1"
            />
          </div>
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[85vh] w-[min(1120px,95vw)] max-w-none overflow-y-auto sm:max-w-none">
          <DialogHeader>
            <DialogTitle>{editingId ? '编辑测试用例' : '新建测试用例'}</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleSubmit}>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label className="text-sm font-medium text-slate-700">用例名称</label>
                <Input
                  placeholder="如: 用户登录-正常流程"
                  className="mt-1.5"
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                  required
                />
                {duplicateCase && (
                  <p className="mt-1 text-[11px] text-red-500">
                    名称已存在，建议加场景后缀区分，如「-密码错误」「-未登录」「-参数缺失」
                  </p>
                )}
                {sameApiCases.length > 0 && (
                  <p className="mt-1 text-[11px] text-slate-400">
                    同接口已有 {sameApiCases.length} 条：
                    {sameApiCases
                      .slice(0, 3)
                      .map((item) => item.name)
                      .join('、')}
                    {sameApiCases.length > 3 ? ' 等' : ''}
                  </p>
                )}
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">所属模块</label>
                <Input
                  placeholder="如: 认证模块"
                  className="mt-1.5"
                  value={form.module}
                  onChange={(event) => setForm({ ...form, module: event.target.value })}
                />
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">优先级</label>
                <select
                  className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                  value={form.priority}
                  onChange={(event) => setForm({ ...form, priority: event.target.value })}
                >
                  {['P0', 'P1', 'P2', 'P3'].map((priority) => (
                    <option key={priority} value={priority}>
                      {priority}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="text-sm font-medium text-slate-700">用例类型</label>
                <select
                  className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                  value={kind}
                  onChange={(event) => setKind(event.target.value as 'api' | 'ui')}
                >
                  <option value="api">接口用例</option>
                  <option value="ui">UI 用例（Playwright）</option>
                </select>
              </div>
              <div>
                <label className="text-sm font-medium text-slate-700">编排模式</label>
                <select
                  className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                  value={mode}
                  onChange={(event) => setMode(event.target.value as 'ast' | 'code')}
                >
                  <option value="ast">可视化步骤（JSON AST）</option>
                  <option value="code">
                    {kind === 'ui' ? '代码模式（pytest + playwright）' : '代码模式（pytest）'}
                  </option>
                </select>
              </div>
            </div>

            <div className="rounded-md border border-slate-200 p-3">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-slate-700">数据驱动</p>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    按数据集每一行执行一次用例，行内字段用 {'{{字段名}}'} 注入路径、请求头或请求体
                  </p>
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-600">
                  <input
                    type="checkbox"
                    checked={dataDriven}
                    onChange={(event) => {
                      setDataDriven(event.target.checked);
                      if (!event.target.checked) setDataSetId('');
                    }}
                  />
                  启用
                </label>
              </div>
              {dataDriven && (
                <div className="mt-3 space-y-2">
                  <select
                    className="w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                    value={dataSetId}
                    onChange={(event) => setDataSetId(event.target.value)}
                    required
                  >
                    <option value="">请选择数据集</option>
                    {datasets.map((dataset) => (
                      <option key={dataset.id} value={dataset.id}>
                        {dataset.name}（{dataset.rows_count} 行）
                      </option>
                    ))}
                  </select>
                  {datasets.length === 0 && (
                    <p className="text-[11px] text-amber-600">
                      当前项目暂无数据集，请先到「数据管理」导入数据。
                    </p>
                  )}
                  {activeDataset && (
                    <div className="rounded bg-slate-50 p-2">
                      <p className="text-[11px] text-slate-500">
                        可用字段（{activeDataset.rows_count} 行），点击复制占位符：
                      </p>
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {activeDataset.columns.map((column) => (
                          <button
                            key={column}
                            type="button"
                            onClick={() => {
                              navigator.clipboard?.writeText(`{{${column}}}`);
                              toast.success(`已复制 {{${column}}}`);
                            }}
                            className="rounded border border-slate-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-600 hover:border-blue-300 hover:text-blue-600"
                          >
                            {`{{${column}}}`}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            {mode === 'ast' && kind === 'ui' && (
              <div className="space-y-3">
                <div className="rounded-md border border-slate-200 p-3">
                  <p className="text-sm font-medium text-slate-700">浏览器矩阵</p>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    同一用例在每个选中的浏览器各执行一次；执行时还可在运行选项中临时裁剪
                  </p>
                  <div className="mt-2 flex gap-5">
                    {BROWSER_OPTIONS.map((option) => (
                      <label
                        key={option.value}
                        className="flex items-center gap-1.5 text-xs text-slate-600"
                      >
                        <input
                          type="checkbox"
                          checked={uiBrowsers.includes(option.value)}
                          onChange={(event) =>
                            setUiBrowsers((prev) =>
                              event.target.checked
                                ? [...prev, option.value]
                                : prev.filter((item) => item !== option.value)
                            )
                          }
                        />
                        {option.label}
                      </label>
                    ))}
                  </div>
                  {uiBrowsers.length === 0 && (
                    <p className="mt-1.5 text-[11px] text-amber-600">
                      请至少选择一个浏览器，否则保存后不会执行
                    </p>
                  )}
                </div>

                <UiStepsEditor steps={uiSteps} onChange={setUiSteps} elements={uiElements} />

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs font-medium text-slate-600">
                      UI 前置步骤（JSON 数组，可选）
                    </label>
                    <textarea
                      className="mt-1 h-24 w-full rounded border border-slate-200 bg-white p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                      placeholder='[{"action":"goto","path":"/login"}]'
                      value={setupText}
                      onChange={(event) => setSetupText(event.target.value)}
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium text-slate-600">
                      UI 后置步骤（JSON 数组，可选）
                    </label>
                    <textarea
                      className="mt-1 h-24 w-full rounded border border-slate-200 bg-white p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                      placeholder='[{"action":"screenshot","full_page":true}]'
                      value={teardownText}
                      onChange={(event) => setTeardownText(event.target.value)}
                    />
                  </div>
                </div>
              </div>
            )}

            {mode === 'ast' && kind === 'api' && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <label className="text-sm font-medium text-slate-700">测试步骤</label>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-7 text-xs"
                  onClick={() => setSteps((prev) => [...prev, emptyStep()])}
                >
                  <Plus className="mr-1 h-3 w-3" />
                  添加步骤
                </Button>
              </div>
              <div className="max-h-[30rem] space-y-2 overflow-y-auto pr-1">
                {steps.map((step, index) => (
                  <div key={index} className="rounded-md border border-slate-200 bg-slate-50 p-3">
                    <div className="mb-2 flex items-center gap-2">
                      <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-100 text-xs font-medium text-blue-700">
                        {index + 1}
                      </span>
                      <Input
                        placeholder="步骤名称（可选）"
                        className="h-7 flex-1 bg-white text-xs"
                        value={step.name}
                        onChange={(event) => updateStep(index, { name: event.target.value })}
                      />
                      <button
                        type="button"
                        onClick={() =>
                          setSteps((prev) =>
                            prev.length === 1 ? prev : prev.filter((_, i) => i !== index)
                          )
                        }
                        className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-500"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                      <select
                        className="rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                        value={step.apiId}
                        onChange={(event) => {
                          const apiId = event.target.value;
                          const apiItem = apis.find((item) => String(item.id) === apiId);
                          updateStep(index, {
                            apiId,
                            method: apiItem?.method ?? step.method,
                            path: apiItem?.path ?? step.path,
                          });
                        }}
                      >
                        <option value="">选择接口（可选）</option>
                        {apis.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.method} {item.path}
                          </option>
                        ))}
                      </select>
                      <select
                        className="rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                        value={step.method}
                        onChange={(event) =>
                          updateStep(index, { method: event.target.value as HttpMethod })
                        }
                      >
                        {methodOptions.map((method) => (
                          <option key={method} value={method}>
                            {method}
                          </option>
                        ))}
                      </select>
                      <Input
                        placeholder="/api/v1/..."
                        className="col-span-1 h-7 font-mono text-xs"
                        value={step.path}
                        onChange={(event) => updateStep(index, { path: event.target.value })}
                        required
                      />
                      <Input
                        placeholder="如 200 或 {{expected_status}}"
                        className="h-7 text-xs"
                        value={step.expectedStatus}
                        onChange={(event) =>
                          updateStep(index, { expectedStatus: event.target.value })
                        }
                      />
                    </div>
                    <Input
                      placeholder="响应包含（可选，支持 {{字段}}，如：密码错误）"
                      className="mt-2 h-7 text-xs"
                      value={step.expectedContains}
                      onChange={(event) =>
                        updateStep(index, { expectedContains: event.target.value })
                      }
                    />
                    <Input
                      placeholder="错误文案断言（可选）：如 {{expect_message}}，该行无值时自动跳过"
                      className="mt-2 h-7 text-xs"
                      value={step.expectedMessage}
                      onChange={(event) =>
                        updateStep(index, { expectedMessage: event.target.value })
                      }
                    />
                    <textarea
                      className="mt-2 h-16 w-full rounded border border-slate-200 bg-white p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                      placeholder='请求体 JSON（可选），支持 {{变量}} 占位'
                      value={step.body}
                      onChange={(event) => updateStep(index, { body: event.target.value })}
                    />
                    <div className="mt-2 grid grid-cols-2 gap-1.5">
                      <textarea
                        className="h-14 w-full rounded border border-slate-200 bg-white p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                        placeholder='请求头 JSON（可选），如 {"Authorization": "Bearer {{token}}"}'
                        value={step.headers}
                        onChange={(event) => updateStep(index, { headers: event.target.value })}
                      />
                      <textarea
                        className="h-14 w-full rounded border border-slate-200 bg-white p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                        placeholder='查询参数 JSON（可选），如 {"status": "active"}'
                        value={step.params}
                        onChange={(event) => updateStep(index, { params: event.target.value })}
                      />
                    </div>
                    <div className="mt-2 grid grid-cols-4 gap-1.5">
                      <Input
                        className="h-7 text-xs"
                        placeholder="等待(ms)"
                        value={step.waitBefore}
                        onChange={(event) =>
                          updateStep(index, { waitBefore: event.target.value })
                        }
                      />
                      <Input
                        className="h-7 text-xs"
                        placeholder="重试次数"
                        value={step.retry}
                        onChange={(event) => updateStep(index, { retry: event.target.value })}
                      />
                      <Input
                        className="h-7 text-xs"
                        placeholder="重复次数"
                        value={step.repeat}
                        onChange={(event) => updateStep(index, { repeat: event.target.value })}
                      />
                      <Input
                        className="h-7 font-mono text-xs"
                        placeholder="条件，如 {{token}} == x"
                        value={step.when}
                        onChange={(event) => updateStep(index, { when: event.target.value })}
                      />
                    </div>

                    <div className="mt-2 flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() =>
                          updateStep(index, {
                            assertions: [
                              ...step.assertions,
                              { type: 'jsonpath', expr: '$.data.id', op: 'eq', expected: '' },
                            ],
                          })
                        }
                        className="rounded border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-600 hover:border-blue-300 hover:text-blue-600"
                      >
                        + 断言
                      </button>
                      <a
                        href="/help#assertion"
                        target="_blank"
                        rel="noreferrer"
                        title="查看断言使用说明"
                        className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-slate-300 text-slate-400 hover:border-blue-400 hover:text-blue-600"
                      >
                        <HelpCircle className="h-3.5 w-3.5" />
                      </a>
                      <button
                        type="button"
                        onClick={() =>
                          updateStep(index, {
                            extracts: [
                              ...step.extracts,
                              {
                                name: `var_${step.extracts.length + 1}`,
                                source: 'body',
                                expr: '$.data.token',
                              },
                            ],
                          })
                        }
                        className="rounded border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-600 hover:border-blue-300 hover:text-blue-600"
                      >
                        + 变量提取
                      </button>
                      <a
                        href="/help#extract"
                        target="_blank"
                        rel="noreferrer"
                        title="查看变量提取使用说明"
                        className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-slate-300 text-slate-400 hover:border-blue-400 hover:text-blue-600"
                      >
                        <HelpCircle className="h-3.5 w-3.5" />
                      </a>
                      <span className="text-[10px] text-slate-400">
                        提取的变量可在后续步骤用 {'{{变量名}}'} 引用
                      </span>
                    </div>

                    {step.assertions.length > 0 && (
                      <div className="mt-2 space-y-1.5 rounded border border-slate-200 bg-white p-2">
                        <p className="flex items-center gap-1 text-[11px] font-medium text-slate-500">
                          高级断言
                          <a
                            href="/help#assertion"
                            target="_blank"
                            rel="noreferrer"
                            title="查看断言使用说明"
                            className="inline-flex h-4 w-4 items-center justify-center rounded-full border border-slate-300 text-slate-400 hover:border-blue-400 hover:text-blue-600"
                          >
                            <HelpCircle className="h-3 w-3" />
                          </a>
                        </p>
                        {step.assertions.map((assertion, assertionIndex) => (
                          <div key={assertionIndex} className="flex items-center gap-1.5">
                            <select
                              className="w-28 rounded border border-slate-200 px-1.5 py-1 text-[11px]"
                              value={assertion.type}
                              onChange={(event) => {
                                const nextType = event.target.value as ExtraAssertionForm['type'];
                                updateStep(index, {
                                  assertions: step.assertions.map((item, i) =>
                                    i === assertionIndex
                                      ? {
                                          ...item,
                                          type: nextType,
                                          op: nextType === 'response_time' ? 'lte' : item.op,
                                          expected:
                                            nextType === 'response_time' ? '3000' : item.expected,
                                        }
                                      : item
                                  ),
                                });
                              }}
                            >
                              {Object.entries(assertionTypeLabels).map(([value, label]) => (
                                <option key={value} value={value}>
                                  {label}
                                </option>
                              ))}
                            </select>
                            {assertion.type !== 'response_time' &&
                              assertion.type !== 'json_schema' && (
                              <Input
                                className="h-7 flex-1 bg-white font-mono text-[11px]"
                                placeholder={
                                  assertion.type === 'header'
                                    ? '响应头名，如 Content-Type'
                                    : assertion.type === 'regex'
                                      ? '正则表达式，如 "token"\\s*:\\s*"\\w+"'
                                      : assertion.type === 'xpath'
                                        ? 'XPath，如 ./root/user/name'
                                        : 'JSONPath，如 $.data.id'
                                }
                                value={assertion.expr}
                                onChange={(event) =>
                                  updateStep(index, {
                                    assertions: step.assertions.map((item, i) =>
                                      i === assertionIndex
                                        ? { ...item, expr: event.target.value }
                                        : item
                                    ),
                                  })
                                }
                              />
                            )}
                            <select
                              className="w-20 rounded border border-slate-200 px-1.5 py-1 text-[11px]"
                              value={assertion.op}
                              onChange={(event) =>
                                updateStep(index, {
                                  assertions: step.assertions.map((item, i) =>
                                    i === assertionIndex
                                      ? { ...item, op: event.target.value }
                                      : item
                                  ),
                                })
                              }
                            >
                              {operatorOptions.map((op) => (
                                <option key={op} value={op}>
                                  {op}
                                </option>
                              ))}
                            </select>
                            <Input
                              className="h-7 flex-1 bg-white text-[11px]"
                              placeholder={
                                assertion.type === 'response_time'
                                  ? '毫秒，如 3000'
                                  : assertion.type === 'json_schema'
                                    ? 'JSON Schema，如 {"type":"object","required":["code"]}'
                                    : '期望值'
                              }
                              value={assertion.expected}
                              onChange={(event) =>
                                updateStep(index, {
                                  assertions: step.assertions.map((item, i) =>
                                    i === assertionIndex
                                      ? { ...item, expected: event.target.value }
                                      : item
                                  ),
                                })
                              }
                            />
                            <button
                              type="button"
                              onClick={() =>
                                updateStep(index, {
                                  assertions: step.assertions.filter(
                                    (_, i) => i !== assertionIndex
                                  ),
                                })
                              }
                              className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-500"
                            >
                              <Trash2 className="h-3 w-3" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}

                    {step.extracts.length > 0 && (
                      <div className="mt-2 space-y-1.5 rounded border border-slate-200 bg-white p-2">
                        <p className="flex items-center gap-1 text-[11px] font-medium text-slate-500">
                          变量提取
                          <a
                            href="/help#extract"
                            target="_blank"
                            rel="noreferrer"
                            title="查看变量提取使用说明"
                            className="inline-flex h-4 w-4 items-center justify-center rounded-full border border-slate-300 text-slate-400 hover:border-blue-400 hover:text-blue-600"
                          >
                            <HelpCircle className="h-3 w-3" />
                          </a>
                        </p>
                        {step.extracts.map((rule, ruleIndex) => (
                          <div key={ruleIndex} className="flex items-center gap-1.5">
                            <Input
                              className="h-7 w-32 bg-white font-mono text-[11px]"
                              placeholder="变量名"
                              value={rule.name}
                              onChange={(event) =>
                                updateStep(index, {
                                  extracts: step.extracts.map((item, i) =>
                                    i === ruleIndex ? { ...item, name: event.target.value } : item
                                  ),
                                })
                              }
                            />
                            <select
                              className="w-24 rounded border border-slate-200 px-1.5 py-1 text-[11px]"
                              value={rule.source}
                              onChange={(event) =>
                                updateStep(index, {
                                  extracts: step.extracts.map((item, i) =>
                                    i === ruleIndex
                                      ? {
                                          ...item,
                                          source: event.target.value as ExtractForm['source'],
                                        }
                                      : item
                                  ),
                                })
                              }
                            >
                              <option value="body">响应体</option>
                              <option value="header">响应头</option>
                              <option value="status_code">状态码</option>
                            </select>
                            <Input
                              className="h-7 flex-1 bg-white font-mono text-[11px]"
                              placeholder={rule.source === 'header' ? '响应头名' : 'JSONPath'}
                              value={rule.expr}
                              disabled={rule.source === 'status_code'}
                              onChange={(event) =>
                                updateStep(index, {
                                  extracts: step.extracts.map((item, i) =>
                                    i === ruleIndex ? { ...item, expr: event.target.value } : item
                                  ),
                                })
                              }
                            />
                            <button
                              type="button"
                              onClick={() =>
                                updateStep(index, {
                                  extracts: step.extracts.filter((_, i) => i !== ruleIndex),
                                })
                              }
                              className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-500"
                            >
                              <Trash2 className="h-3 w-3" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
              <p className="mt-1.5 text-[11px] text-slate-400">
                状态码与响应包含支持 {'{{字段}}'} 占位符，可配合数据驱动为每行设置不同预期；支持 JSONPath、响应头、响应时间、JSON Schema、正则与 XPath 断言。
                内置动态变量：{'{{$timestamp}}'}、{'{{$uuid}}'}、{'{{$randomInt}}'}、{'{{$randomString}}'}，数据驱动行可用 {'{{row.字段}}'} 引用。
              </p>
              <div className="mt-3 grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-medium text-slate-600">
                    前置步骤（JSON 数组，可选）
                  </label>
                  <textarea
                    className="mt-1 h-28 w-full rounded border border-slate-200 bg-white p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                    placeholder='[{"name":"登录取 token","method":"POST","path":"/api/v1/auth/login","extract":[{"name":"token","expr":"$.data.token"}]}]'
                    value={setupText}
                    onChange={(event) => setSetupText(event.target.value)}
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">
                    后置步骤（JSON 数组，可选）
                  </label>
                  <textarea
                    className="mt-1 h-28 w-full rounded border border-slate-200 bg-white p-2 font-mono text-[11px] outline-none focus:border-blue-400"
                    placeholder='[{"name":"清理数据","method":"DELETE","path":"/api/v1/orders/{{order_id}}"}]'
                    value={teardownText}
                    onChange={(event) => setTeardownText(event.target.value)}
                  />
                </div>
              </div>
            </div>
            )}

            {mode === 'code' && (
              <div>
                <label className="text-sm font-medium text-slate-700">
                  用例代码（pytest 函数）
                </label>
                <textarea
                  className="mt-1.5 h-64 w-full rounded-md border border-slate-200 p-3 font-mono text-xs outline-none focus:border-blue-400"
                  placeholder={
                    kind === 'ui'
                      ? 'def test_login_page():\n    # playwright 已在执行环境中安装，可直接使用 sync_api\n    ...'
                      : 'def test_health(api):\n    response = api.get("/api/v1/health/")\n    assert response.status_code == 200'
                  }
                  value={codeText}
                  onChange={(event) => setCodeText(event.target.value)}
                />
                <p className="mt-1 text-[11px] text-slate-400">
                  {kind === 'ui'
                    ? '文件以 ui_code_case_<用例ID>.py 生成并被 pytest 收集；可直接使用 playwright.sync_api 编写浏览器操作与断言。'
                    : '可使用 api 客户端发起请求，支持直接编写断言逻辑。'}
                </p>
              </div>
            )}

            <div className="sticky bottom-0 z-10 -mx-6 -mb-6 mt-2 flex justify-end gap-2 border-t border-slate-100 bg-white px-6 py-3">
              <Button type="button" variant="outline" size="sm" onClick={() => setOpen(false)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={saving}>
                {saving && <Loader2 className="mr-1 h-3 w-3 animate-spin" />}
                保存
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(runCase)} onOpenChange={(value) => !value && setRunCase(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>执行用例</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleRun}>
            <p className="text-sm text-slate-600">{runCase?.name}</p>
            <div>
              <label className="text-sm font-medium text-slate-700">执行环境</label>
              <select
                className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                value={runEnvId}
                onChange={(event) => setRunEnvId(event.target.value)}
                required
              >
                {environments.length === 0 && <option value="">请先创建环境</option>}
                {environments.map((environment) => (
                  <option key={environment.id} value={environment.id}>
                    {environment.name} - {environment.label || environment.base_url}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setRunCase(null)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={running || !runEnvId}>
                {running && <Loader2 className="mr-1 h-3 w-3 animate-spin" />}
                开始执行
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      {/* 步骤试运行 */}
      <Dialog
        open={Boolean(dryRunCase)}
        onOpenChange={(value) => {
          if (!value) {
            setDryRunCase(null);
            setDryRunResult(null);
          }
        }}
      >
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>步骤试运行</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <p className="text-xs text-slate-500">
              {dryRunCase?.name} · 同步执行整条 UI 步骤，逐步返回结果，不产生正式执行记录
            </p>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  执行环境（可选）
                </label>
                <select
                  value={dryRunEnvId}
                  onChange={(event) => setDryRunEnvId(event.target.value)}
                  className="h-9 w-full rounded-md border border-slate-200 bg-white px-2 text-xs text-slate-600 outline-none focus:border-blue-400"
                >
                  <option value="">不指定（用用例/环境默认地址）</option>
                  {environments.map((environment) => (
                    <option key={environment.id} value={environment.id}>
                      {environment.name} - {environment.label || environment.base_url}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">浏览器</label>
                <select
                  value={dryRunBrowser}
                  onChange={(event) => setDryRunBrowser(event.target.value as BrowserName)}
                  className="h-9 rounded-md border border-slate-200 bg-white px-2 text-xs text-slate-600 outline-none focus:border-blue-400"
                >
                  {BROWSER_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
              <Button type="button" size="sm" onClick={handleDryRun} disabled={dryRunning}>
                {dryRunning && <Loader2 className="mr-1 h-3 w-3 animate-spin" />}
                {dryRunning ? '试运行中...' : '开始试运行'}
              </Button>
            </div>

            {dryRunResult && (
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
                  <StatusBadge variant={dryRunResult.passed ? 'success' : 'error'}>
                    {dryRunResult.passed ? '通过' : '失败'}
                  </StatusBadge>
                  <span>浏览器：{dryRunResult.browser}</span>
                  <span>耗时：{dryRunResult.elapsed_ms} ms</span>
                  <span>步骤数：{dryRunResult.results.length}</span>
                </div>
                <div className="max-h-64 overflow-y-auto rounded-lg border border-slate-200">
                  <table className="w-full">
                    <thead>
                      <tr className="border-b border-slate-100 bg-slate-50/60">
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">#</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">步骤</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">结果</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">耗时</th>
                        <th className="px-3 py-2 text-left text-[11px] font-medium text-slate-500">说明</th>
                      </tr>
                    </thead>
                    <tbody>
                      {dryRunResult.results.map((item) => (
                        <tr key={item.index} className="border-b border-slate-50 last:border-0">
                          <td className="px-3 py-2 text-[11px] text-slate-400">{item.index}</td>
                          <td className="px-3 py-2 text-[11px] text-slate-600">
                            {item.name || item.action}
                          </td>
                          <td className="px-3 py-2">
                            <span
                              className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${
                                item.status === 'passed'
                                  ? 'bg-emerald-50 text-emerald-600'
                                  : 'bg-red-50 text-red-600'
                              }`}
                            >
                              {item.status === 'passed' ? '通过' : '失败'}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-[11px] text-slate-500">
                            {item.duration_ms} ms
                          </td>
                          <td className="px-3 py-2 text-[11px] text-red-600">
                            {item.message ? item.message.split('\n')[0] : ''}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {dryRunResult.screenshot && (
                  <div className="rounded border border-slate-200 p-2">
                    <div className="mb-1 text-[11px] text-slate-500">失败截图</div>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={dryRunResult.screenshot}
                      alt="试运行失败截图"
                      className="max-h-64 w-auto rounded border border-slate-100"
                    />
                  </div>
                )}
                {Object.keys(dryRunResult.variables).length > 0 && (
                  <div className="rounded border border-slate-200 bg-slate-50/60 p-2 text-[11px] text-slate-500">
                    提取变量：
                    {Object.entries(dryRunResult.variables).map(([key, value]) => (
                      <span key={key} className="ml-2 font-mono">
                        {key}={String(value)}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
