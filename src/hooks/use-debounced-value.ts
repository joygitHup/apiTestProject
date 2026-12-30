'use client';

import { useEffect, useState } from 'react';

/**
 * 输入防抖：列表页搜索框每敲一个字符都会重建查询参数，
 * 用它把请求频率降到停顿 300ms 后一次，避免无谓的接口压力与闪烁。
 */
export function useDebouncedValue<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);

  return debounced;
}
