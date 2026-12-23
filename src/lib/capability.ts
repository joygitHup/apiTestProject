'use client';

import { useCallback } from 'react';

import { useAuth } from '@/components/auth-provider';
import type { User } from '@/lib/types';

/** 与后端 capability_matches 保持一致：支持 * 与 资源:* 通配。 */
export function hasCapability(
  user: User | null | undefined,
  required: string
): boolean {
  if (!user) return false;
  if (user.is_platform_admin) return true;
  if (!required) return true;
  for (const permission of user.permissions ?? []) {
    const code = String(permission).trim();
    if (code === '*' || code === required) return true;
    if (code.endsWith(':*') && required.startsWith(code.slice(0, -1))) return true;
  }
  return false;
}

/** 返回 can(code) 判定函数，用于隐藏无权限的操作按钮。 */
export function useCapability() {
  const { user } = useAuth();
  return useCallback((required: string) => hasCapability(user, required), [user]);
}
