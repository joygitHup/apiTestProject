'use client';

/**
 * UI 编排相关枚举的唯一来源。
 *
 * 与后端保持一致的对应关系：
 * - 定位器类型 ↔ apps/uiauto/schema.py: LOCATOR_TYPES
 * - 步骤动作   ↔ apps/uiauto/schema.py: UI_ACTIONS
 * 新增动作/定位器时只改这里 + 后端 schema，避免组件里各写一份导致漂移。
 */
import type { UiLocator } from '@/lib/types';

export const UI_LOCATOR_TYPES: Array<{
  value: UiLocator['type'];
  /** 编排器下拉用的短标签 */
  label: string;
  /** 元素库表单用的完整说明 */
  title: string;
  placeholder: string;
}> = [
  { value: 'css', label: 'CSS', title: 'CSS 选择器', placeholder: '#submit 或 .login-btn' },
  { value: 'xpath', label: 'XPath', title: 'XPath', placeholder: '//button[@type="submit"]' },
  { value: 'text', label: '文本', title: '文本内容', placeholder: '登录' },
  { value: 'role', label: 'ARIA 角色', title: 'ARIA 角色', placeholder: 'button（名称填“登录”）' },
  { value: 'placeholder', label: '占位文本', title: '占位文本', placeholder: '用户名' },
  { value: 'label', label: '表单标签', title: '表单标签', placeholder: '记住密码' },
  { value: 'testid', label: '测试 ID', title: '测试 ID', placeholder: 'login-submit' },
  { value: 'title', label: '标题属性', title: '标题属性', placeholder: '提示信息' },
  { value: 'alt', label: '替代文本', title: '图片替代文本', placeholder: '用户头像' },
];

export const UI_LOCATOR_PLACEHOLDERS: Record<string, string> = Object.fromEntries(
  UI_LOCATOR_TYPES.map((item) => [item.value, item.placeholder])
);

export const UI_ACTION_OPTIONS: Array<{ value: string; label: string }> = [
  { value: 'goto', label: '打开页面' },
  { value: 'reload', label: '刷新页面' },
  { value: 'back', label: '后退' },
  { value: 'forward', label: '前进' },
  { value: 'click', label: '点击' },
  { value: 'fill', label: '输入' },
  { value: 'select', label: '下拉选择' },
  { value: 'check', label: '勾选' },
  { value: 'uncheck', label: '取消勾选' },
  { value: 'hover', label: '悬停' },
  { value: 'press', label: '按键' },
  { value: 'wait', label: '等待' },
  { value: 'wait_for', label: '等待元素状态' },
  { value: 'screenshot', label: '截图' },
  { value: 'upload', label: '上传文件' },
  { value: 'save_state', label: '保存登录态' },
  { value: 'expect', label: '断言' },
  { value: 'extract', label: '提取变量' },
];
