'use client';

/**
 * UI 步骤编排器：动作 + 目标（元素库/内联定位器）+ 断言的可视化编辑器。
 */
import { useState } from 'react';
import { Code2, HelpCircle, Plus, Trash2 } from 'lucide-react';
import { toast } from 'sonner';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { apiRequest } from '@/lib/api';
import { UI_ACTION_OPTIONS, UI_LOCATOR_TYPES } from '@/lib/ui-meta';
import type {
  UiCodeImportResult,
  UiElement,
  UiLocator,
  UiStep,
} from '@/lib/types';

export { UI_ACTION_OPTIONS, UI_LOCATOR_TYPES };

export const UI_EXPECT_TYPES: Array<{ value: string; label: string; needsTarget: boolean; needsExpected: boolean }> = [
  { value: 'visible', label: '元素可见', needsTarget: true, needsExpected: false },
  { value: 'hidden', label: '元素不可见', needsTarget: true, needsExpected: false },
  { value: 'attached', label: '元素存在', needsTarget: true, needsExpected: false },
  { value: 'enabled', label: '元素可用', needsTarget: true, needsExpected: false },
  { value: 'disabled', label: '元素禁用', needsTarget: true, needsExpected: false },
  { value: 'checked', label: '已勾选', needsTarget: true, needsExpected: false },
  { value: 'text_contains', label: '文本包含', needsTarget: true, needsExpected: true },
  { value: 'text_equals', label: '文本等于', needsTarget: true, needsExpected: true },
  { value: 'value', label: '输入值等于', needsTarget: true, needsExpected: true },
  { value: 'value_contains', label: '输入值包含', needsTarget: true, needsExpected: true },
  { value: 'attribute', label: '属性匹配', needsTarget: true, needsExpected: true },
  { value: 'count', label: '元素数量', needsTarget: true, needsExpected: true },
  { value: 'url', label: '页面地址', needsTarget: false, needsExpected: true },
  { value: 'title', label: '页面标题', needsTarget: false, needsExpected: true },
];

export const TARGET_ACTIONS = new Set([
  'click',
  'fill',
  'select',
  'check',
  'uncheck',
  'hover',
  'upload',
  'wait_for',
  'extract',
]);

const WAIT_STATES = ['visible', 'hidden', 'attached', 'detached'];

export const emptyUiStep = (): UiStep => ({
  action: 'goto',
  name: '',
  path: '/',
});

/** 步骤摘要：列表中展示动作、目标与关键值。 */
export function describeUiStep(step: UiStep, elements: UiElement[]): string {
  const actionLabel =
    UI_ACTION_OPTIONS.find((item) => item.value === step.action)?.label ?? step.action;
  if (step.action === 'goto') {
    return `${actionLabel} ${step.url || step.path || ''}`;
  }
  if (step.action === 'wait') {
    return `${actionLabel} ${step.ms ?? 0} ms`;
  }
  if (step.action === 'press' && !step.target) {
    return `${actionLabel} ${step.key ?? ''}`;
  }
  const target = step.target ?? {};
  let targetText = '';
  if (target.element_id) {
    const element = elements.find((item) => item.id === Number(target.element_id));
    targetText = element ? `元素「${element.name}」` : `元素 #${target.element_id}`;
  } else {
    const locator = target.locator ?? target.locators?.[0];
    targetText = locator ? `${locator.type}=${locator.value}` : '未选择目标';
  }
  if (step.action === 'expect') {
    const assertType = step.assert?.type ?? '';
    const label =
      UI_EXPECT_TYPES.find((item) => item.value === assertType)?.label ?? assertType;
    const expected =
      step.assert?.expected === undefined ? '' : ` ${String(step.assert.expected)}`;
    return `${actionLabel}：${label}${expected}`;
  }
  const value = step.value === undefined || step.value === null ? '' : ` = ${String(step.value)}`;
  return `${actionLabel} ${targetText}${value}`;
}

interface UiStepsEditorProps {
  steps: UiStep[];
  onChange: (steps: UiStep[]) => void;
  elements: UiElement[];
}

export function UiStepsEditor({ steps, onChange, elements }: UiStepsEditorProps) {
  const [locatorHelpOpen, setLocatorHelpOpen] = useState(false);
  // 粘贴 Playwright 代码片段导入为步骤，替代在线录制
  const [importOpen, setImportOpen] = useState(false);
  const [importCode, setImportCode] = useState('');
  const [importing, setImporting] = useState(false);
  const [importWarnings, setImportWarnings] = useState<string[]>([]);

  const handleImportCode = async () => {
    if (!importCode.trim()) {
      toast.error('请粘贴 Playwright 代码片段');
      return;
    }
    setImporting(true);
    try {
      const result = await apiRequest<UiCodeImportResult>('/testcases/import-ui-code/', {
        method: 'POST',
        body: { code: importCode },
      });
      onChange([...steps, ...result.steps]);
      setImportWarnings(result.warnings);
      if (result.warnings.length) {
        toast.warning(`已导入 ${result.total} 个步骤，${result.warnings.length} 行未识别`);
      } else {
        toast.success(`已导入 ${result.total} 个步骤`);
        setImportOpen(false);
        setImportCode('');
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '代码导入失败');
    } finally {
      setImporting(false);
    }
  };

  const patchStep = (index: number, patch: Partial<UiStep>) => {
    onChange(steps.map((step, position) => (position === index ? { ...step, ...patch } : step)));
  };

  const patchAction = (index: number, action: string) => {
    const step = steps[index];
    const next: UiStep = { ...step, action };
    if (action === 'goto' && !next.path && !next.url) next.path = '/';
    if (!TARGET_ACTIONS.has(action) && action !== 'expect') delete next.target;
    onChange(steps.map((item, position) => (position === index ? next : item)));
  };

  const patchTarget = (index: number, target: UiStep['target']) => {
    patchStep(index, { target });
  };

  const setTargetMode = (index: number, mode: 'element' | 'inline') => {
    const step = steps[index];
    const locators = step.target?.locators ?? [];
    if (mode === 'inline') {
      const locator = step.target?.locator ?? locators[0] ?? { type: 'css' as const, value: '' };
      patchTarget(index, { locator });
      return;
    }
    const element = elements.find((item) => item.id === Number(step.target?.element_id));
    patchTarget(index, { element_id: element?.id ?? elements[0]?.id });
  };

  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <label className="text-sm font-medium text-slate-700">UI 步骤</label>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-7 text-xs"
            onClick={() => {
              setImportWarnings([]);
              setImportOpen(true);
            }}
          >
            <Code2 className="mr-1 h-3 w-3" />
            导入代码
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-7 text-xs"
            onClick={() => onChange([...steps, emptyUiStep()])}
          >
            <Plus className="mr-1 h-3 w-3" />
            添加步骤
          </Button>
        </div>
      </div>

      <div className="max-h-[30rem] space-y-2 overflow-y-auto pr-1">
        {steps.map((step, index) => {
          const needsTarget = TARGET_ACTIONS.has(step.action) || step.action === 'expect';
          const target = step.target ?? {};
          const mode: 'element' | 'inline' = target.element_id ? 'element' : 'inline';
          const inlineLocator = target.locator ?? target.locators?.[0] ?? { type: 'css', value: '' };
          const assertConfig = step.assert ?? { type: 'visible' };
          const expectMeta = UI_EXPECT_TYPES.find((item) => item.value === assertConfig.type);
          return (
            <div key={index} className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <div className="mb-2 flex items-center gap-2">
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-100 text-xs font-medium text-blue-700">
                  {index + 1}
                </span>
                <select
                  className="h-7 w-32 rounded border border-slate-200 bg-white px-1.5 text-xs"
                  value={step.action}
                  onChange={(event) => patchAction(index, event.target.value)}
                >
                  {UI_ACTION_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
                <Input
                  placeholder="步骤名称（可选）"
                  className="h-7 flex-1 bg-white text-xs"
                  value={step.name ?? ''}
                  onChange={(event) => patchStep(index, { name: event.target.value })}
                />
                <button
                  type="button"
                  onClick={() =>
                    onChange(
                      steps.length === 1 ? steps : steps.filter((_, position) => position !== index)
                    )
                  }
                  className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-500"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>

              {/* 动作参数 */}
              {step.action === 'goto' && (
                <div className="grid grid-cols-2 gap-2">
                  <Input
                    className="h-7 bg-white font-mono text-xs"
                    placeholder="页面路径或完整地址，如 /login"
                    value={step.path ?? ''}
                    onChange={(event) => patchStep(index, { path: event.target.value })}
                  />
                  <select
                    className="h-7 rounded border border-slate-200 bg-white px-2 text-xs"
                    value={step.wait_until ?? 'load'}
                    onChange={(event) => patchStep(index, { wait_until: event.target.value })}
                  >
                    {['load', 'domcontentloaded', 'networkidle', 'commit'].map((mode) => (
                      <option key={mode} value={mode}>
                        等待 {mode}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              {step.action === 'wait' && (
                <Input
                  className="h-7 w-40 bg-white text-xs"
                  placeholder="等待毫秒，如 1000"
                  value={step.ms === undefined ? '' : String(step.ms)}
                  onChange={(event) => patchStep(index, { ms: Number(event.target.value) || 0 })}
                />
              )}
              {step.action === 'press' && (
                <Input
                  className="h-7 w-52 bg-white font-mono text-xs"
                  placeholder="按键，如 Enter"
                  value={step.key ?? ''}
                  onChange={(event) => patchStep(index, { key: event.target.value })}
                />
              )}
              {step.action === 'screenshot' && (
                <label className="flex items-center gap-1.5 text-[11px] text-slate-600">
                  <input
                    type="checkbox"
                    checked={Boolean(step.full_page)}
                    onChange={(event) => patchStep(index, { full_page: event.target.checked })}
                  />
                  整页截图
                </label>
              )}

              {/* 目标元素 */}
              {needsTarget && (
                <div className="mt-2 space-y-1.5 rounded border border-slate-200 bg-white p-2">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[11px] text-slate-500">目标</span>
                    <select
                      className="h-6 rounded border border-slate-200 px-1 text-[11px]"
                      value={mode}
                      onChange={(event) =>
                        setTargetMode(index, event.target.value as 'element' | 'inline')
                      }
                    >
                      <option value="element">元素库</option>
                      <option value="inline">内联定位器</option>
                    </select>
                    {mode === 'inline' && (
                      <button
                        type="button"
                        onClick={() => setLocatorHelpOpen(true)}
                        title="查看内联定位器用法"
                        aria-label="查看内联定位器用法"
                        className="rounded-full text-slate-400 transition-colors hover:text-blue-600"
                      >
                        <HelpCircle className="h-3.5 w-3.5" />
                      </button>
                    )}
                    {mode === 'element' ? (
                      <select
                        className="h-6 flex-1 rounded border border-slate-200 px-1 text-[11px]"
                        value={String(target.element_id ?? '')}
                        onChange={(event) =>
                          patchTarget(index, { element_id: Number(event.target.value) })
                        }
                      >
                        {elements.length === 0 && <option value="">元素库为空，请先维护元素</option>}
                        {elements.map((element) => (
                          <option key={element.id} value={element.id}>
                            {element.page} / {element.name}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <>
                        <select
                          className="h-6 w-24 rounded border border-slate-200 px-1 text-[11px]"
                          value={inlineLocator.type}
                          onChange={(event) =>
                            patchTarget(index, {
                              locator: {
                                ...inlineLocator,
                                type: event.target.value as UiLocator['type'],
                              },
                            })
                          }
                        >
                          {UI_LOCATOR_TYPES.map((option) => (
                            <option key={option.value} value={option.value}>
                              {option.label}
                            </option>
                          ))}
                        </select>
                        <Input
                          className="h-6 flex-1 font-mono text-[11px]"
                          placeholder="#submit"
                          value={inlineLocator.value}
                          onChange={(event) =>
                            patchTarget(index, {
                              locator: { ...inlineLocator, value: event.target.value },
                            })
                          }
                        />
                        {inlineLocator.type === 'role' && (
                          <Input
                            className="h-6 w-28 text-[11px]"
                            placeholder="可访问名称"
                            value={inlineLocator.name ?? ''}
                            onChange={(event) =>
                              patchTarget(index, {
                                locator: { ...inlineLocator, name: event.target.value },
                              })
                            }
                          />
                        )}
                      </>
                    )}
                  </div>
                </div>
              )}

              {/* 输入值 / 下拉值 / 上传文件 */}
              {(step.action === 'fill' ||
                step.action === 'select' ||
                step.action === 'upload' ||
                step.action === 'scroll') && (
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Input
                    className="h-7 bg-white text-xs"
                    placeholder={
                      step.action === 'upload'
                        ? '文件路径（逗号分隔）'
                        : '值，支持 {{变量}} 占位'
                    }
                    value={step.value === undefined || step.value === null ? '' : String(step.value)}
                    onChange={(event) => patchStep(index, { value: event.target.value })}
                  />
                  {step.action === 'select' && (
                    <Input
                      className="h-7 bg-white text-xs"
                      placeholder="按标签选择（可选，如 管理员）"
                      value={step.label ?? ''}
                      onChange={(event) => patchStep(index, { label: event.target.value })}
                    />
                  )}
                  {step.action === 'upload' && (
                    <span className="self-center text-[11px] text-slate-400">
                      仅支持页面同机可访问的路径
                    </span>
                  )}
                </div>
              )}
              {step.action === 'wait_for' && (
                <div className="mt-2">
                  <select
                    className="h-7 rounded border border-slate-200 bg-white px-2 text-xs"
                    value={step.state ?? 'visible'}
                    onChange={(event) => patchStep(index, { state: event.target.value })}
                  >
                    {WAIT_STATES.map((state) => (
                      <option key={state} value={state}>
                        等待元素 {state}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {/* 断言 */}
              {step.action === 'expect' && (
                <div className="mt-2 grid grid-cols-3 gap-2">
                  <select
                    className="h-7 rounded border border-slate-200 bg-white px-2 text-xs"
                    value={assertConfig.type}
                    onChange={(event) =>
                      patchStep(index, {
                        assert: { ...assertConfig, type: event.target.value },
                      })
                    }
                  >
                    {UI_EXPECT_TYPES.map((item) => (
                      <option key={item.value} value={item.value}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                  <select
                    className="h-7 rounded border border-slate-200 bg-white px-2 text-xs"
                    value={assertConfig.op ?? 'eq'}
                    onChange={(event) =>
                      patchStep(index, {
                        assert: { ...assertConfig, op: event.target.value },
                      })
                    }
                  >
                    {['eq', 'ne', 'contains', 'not_contains', 'gt', 'gte', 'lt', 'lte'].map(
                      (op) => (
                        <option key={op} value={op}>
                          {op}
                        </option>
                      )
                    )}
                  </select>
                  <Input
                    className="h-7 bg-white text-xs"
                    placeholder={expectMeta?.needsExpected === false ? '无需期望值' : '期望值'}
                    disabled={expectMeta?.needsExpected === false}
                    value={
                      assertConfig.expected === undefined || assertConfig.expected === null
                        ? ''
                        : String(assertConfig.expected)
                    }
                    onChange={(event) =>
                      patchStep(index, {
                        assert: { ...assertConfig, expected: event.target.value },
                      })
                    }
                  />
                  {assertConfig.type === 'attribute' && (
                    <Input
                      className="col-span-2 h-7 bg-white text-xs"
                      placeholder="属性名，如 href / value"
                      value={assertConfig.name ?? ''}
                      onChange={(event) =>
                        patchStep(index, {
                          assert: { ...assertConfig, name: event.target.value },
                        })
                      }
                    />
                  )}
                </div>
              )}

              {/* 变量提取 */}
              {step.action === 'extract' && (
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Input
                    className="h-7 bg-white font-mono text-xs"
                    placeholder="变量名，如 welcome"
                    value={step.name ?? ''}
                    onChange={(event) => patchStep(index, { name: event.target.value })}
                  />
                  <select
                    className="h-7 rounded border border-slate-200 bg-white px-2 text-xs"
                    value={step.source ?? 'text'}
                    onChange={(event) => patchStep(index, { source: event.target.value })}
                  >
                    {['text', 'value', 'attribute', 'html', 'count', 'url', 'title'].map(
                      (source) => (
                        <option key={source} value={source}>
                          提取 {source}
                        </option>
                      )
                    )}
                  </select>
                </div>
              )}

              {/* 高级控制 */}
              <div className="mt-2 grid grid-cols-4 gap-1.5">
                <Input
                  className="h-7 text-xs"
                  placeholder="等待(ms)"
                  value={step.wait_before === undefined ? '' : String(step.wait_before)}
                  onChange={(event) =>
                    patchStep(index, {
                      wait_before: event.target.value ? Number(event.target.value) : undefined,
                    })
                  }
                />
                <Input
                  className="h-7 text-xs"
                  placeholder="重试次数"
                  value={step.retry === undefined ? '' : String(step.retry)}
                  onChange={(event) =>
                    patchStep(index, {
                      retry: event.target.value ? Number(event.target.value) : undefined,
                    })
                  }
                />
                <Input
                  className="h-7 text-xs"
                  placeholder="重复次数"
                  value={step.repeat === undefined ? '' : String(step.repeat)}
                  onChange={(event) =>
                    patchStep(index, {
                      repeat: event.target.value ? Number(event.target.value) : undefined,
                    })
                  }
                />
                <Input
                  className="h-7 font-mono text-xs"
                  placeholder="条件，如 {{token}} == x"
                  value={step.when ?? ''}
                  onChange={(event) => patchStep(index, { when: event.target.value })}
                />
              </div>
            </div>
          );
        })}
      </div>
      <p className="mt-1.5 text-[11px] text-slate-400">
        步骤支持 {'{{变量}}'} 占位；元素库目标会自动展开多候选定位器并按顺序回退；断言超时默认使用环境的步骤超时。
      </p>

      <Dialog open={locatorHelpOpen} onOpenChange={setLocatorHelpOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>内联定位器用法</DialogTitle>
          </DialogHeader>
          <div className="max-h-[65vh] space-y-4 overflow-y-auto pr-1 text-[13px] leading-6 text-slate-600">
            <section>
              <h3 className="mb-1 text-sm font-semibold text-slate-800">一、什么时候用内联定位器</h3>
              <ul className="list-inside list-disc space-y-0.5">
                <li>临时验证某个页面元素，不想先在元素库里建记录</li>
                <li>只在本用例出现的一次性元素（如特定弹窗、调试页面）</li>
                <li>需要精确控制候选顺序或使用特殊写法时</li>
              </ul>
              <p className="mt-1 text-[12px] text-slate-500">
                注意：内联定位器只保存一条，没有多候选回退；同一元素被多个用例使用时，
                建议改为元素库引用，改版后只需改一处。
              </p>
            </section>

            <section>
              <h3 className="mb-1 text-sm font-semibold text-slate-800">二、类型与写法</h3>
              <div className="overflow-hidden rounded border border-slate-200">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-slate-100 bg-slate-50 text-left text-slate-500">
                      <th className="px-3 py-1.5">类型</th>
                      <th className="px-3 py-1.5">填写内容</th>
                      <th className="px-3 py-1.5">示例</th>
                    </tr>
                  </thead>
                  <tbody className="text-slate-600">
                    {[
                      ['css', 'CSS 选择器，最常用', '#username / button[type=submit]'],
                      ['xpath', 'XPath 表达式（避免绝对路径）', '//button[normalize-space()="登录"]'],
                      ['text', '元素可见文本', '登录 / 忘记密码'],
                      ['role', 'ARIA 角色 + 右侧可访问名称', 'button + 登录'],
                      ['placeholder', '输入框占位文案', '请输入账号'],
                      ['label', '表单标签文案', '记住密码'],
                      ['testid', 'data-testid 的值', 'login-submit'],
                      ['title', 'title 属性值', '导出报告'],
                      ['alt', '图片替代文本', '用户头像'],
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
              <h3 className="mb-1 text-sm font-semibold text-slate-800">三、使用要点</h3>
              <ul className="list-inside list-disc space-y-0.5">
                <li>选择 role 时必须填「可访问名称」，否则会命中同角色的所有元素</li>
                <li>文本类定位器默认模糊匹配；要精确匹配需在元素库中开启「精确匹配」</li>
                <li>定位器本身不支持 {'{{变量}}'} 插值，只有步骤的「值」「页面路径」支持变量</li>
                <li>同一文本命多个元素时，改用 css 或 role+name 缩小范围</li>
                <li>弹窗/下拉菜单通常挂在 body 末尾，不要写死在某个父容器下</li>
                <li>iframe、Shadow DOM 内的元素当前版本不支持直接定位</li>
              </ul>
            </section>

            <section>
              <h3 className="mb-1 text-sm font-semibold text-slate-800">四、写之前先验证</h3>
              <p>
                不确定写法是否命中时，先到「UI 元素库」页面点击「试定位」：
                填写页面地址即可看到每个候选的命中数量、是否可见、元素标签与文本，
                确认后再把定位器填回用例步骤。
              </p>
            </section>
          </div>
          <div className="flex justify-end">
            <Button variant="outline" size="sm" onClick={() => setLocatorHelpOpen(false)}>
              我知道了
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* 粘贴 Playwright 代码导入为步骤 */}
      <Dialog open={importOpen} onOpenChange={setImportOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>导入 Playwright 代码</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <p className="text-[11px] text-slate-500">
              粘贴 Playwright 脚本片段（可来自 Codegen、单测或手工编写），平台会解析成步骤追加到当前列表。
              支持 goto / click / fill / press / select_option / check / hover / wait_for_timeout / expect 等常用写法。
            </p>
            <textarea
              value={importCode}
              onChange={(event) => setImportCode(event.target.value)}
              rows={12}
              spellCheck={false}
              placeholder={'await page.goto("/login");\nawait page.get_by_label("用户名").fill("admin");\nawait page.get_by_role("button", name="登录").click();\nawait expect(page.get_by_text("欢迎 admin")).to_be_visible();'}
              className="w-full rounded-md border border-slate-200 bg-slate-50 p-3 font-mono text-[12px] text-slate-700 outline-none focus:border-blue-400"
            />
            {importWarnings.length > 0 && (
              <div className="max-h-24 overflow-y-auto rounded border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-700">
                {importWarnings.map((item) => (
                  <div key={item}>· {item}</div>
                ))}
              </div>
            )}
            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setImportOpen(false)}
              >
                关闭
              </Button>
              <Button type="button" size="sm" onClick={handleImportCode} disabled={importing}>
                {importing ? '解析中...' : '解析并追加'}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
