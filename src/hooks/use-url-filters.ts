'use client';

/**
 * 列表筛选与 URL 同步工具：
 * 直接读写 window.location，避免 useSearchParams 触发页面静态化限制。
 */

export function readUrlParams(keys: string[]): Record<string, string> {
  if (typeof window === 'undefined') return {};
  const params = new URLSearchParams(window.location.search);
  const result: Record<string, string> = {};
  for (const key of keys) {
    const value = params.get(key);
    if (value) result[key] = value;
  }
  return result;
}

export function writeUrlParams(values: Record<string, string | number | null | undefined>) {
  if (typeof window === 'undefined') return;
  const params = new URLSearchParams(window.location.search);
  for (const [key, value] of Object.entries(values)) {
    if (value === null || value === undefined || value === '') {
      params.delete(key);
    } else {
      params.set(key, String(value));
    }
  }
  const query = params.toString();
  const url = `${window.location.pathname}${query ? `?${query}` : ''}`;
  window.history.replaceState(null, '', url);
}
