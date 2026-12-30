'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import { AlertCircle, Loader2, ShieldCheck } from 'lucide-react';

import { useAuth } from '@/components/auth-provider';
import { Button } from '@/components/ui/button';

/**
 * 统一身份认证回跳页：后端 302 到此并携带一次性票据，
 * 换取平台 JWT 后按 next 参数回到原页面。
 */
export default function SsoCallbackPage() {
  const router = useRouter();
  const { loginWithSso } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const params = new URLSearchParams(window.location.search);
    const ticket = params.get('ticket');
    const next = params.get('next') || '/';
    if (!ticket) {
      setError('登录回调缺少票据，请返回登录页重新发起统一身份认证');
      return;
    }
    loginWithSso(ticket)
      .then(() => router.replace(next.startsWith('/') && !next.startsWith('//') ? next : '/'))
      .catch((err) => {
        setError(err instanceof Error ? err.message : '统一身份认证登录失败');
      });
  }, [loginWithSso, router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] px-4">
      <div className="w-full max-w-sm rounded-lg border border-slate-200 bg-white px-6 py-8 text-center shadow-sm">
        <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-lg bg-blue-600">
          <ShieldCheck className="h-5 w-5 text-white" />
        </div>

        {error ? (
          <>
            <h1 className="mt-4 text-base font-semibold text-slate-900">登录未完成</h1>
            <div className="mt-3 flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-left">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-500" />
              <p className="text-xs leading-5 text-red-600">{error}</p>
            </div>
            <Button asChild className="mt-5 h-10 w-full bg-[#2563EB] text-sm hover:bg-blue-700">
              <Link href="/login">返回登录页</Link>
            </Button>
          </>
        ) : (
          <>
            <h1 className="mt-4 text-base font-semibold text-slate-900">正在完成登录</h1>
            <p className="mt-1.5 flex items-center justify-center gap-1.5 text-[13px] text-slate-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              正在校验统一身份认证结果...
            </p>
          </>
        )}
      </div>
    </div>
  );
}
