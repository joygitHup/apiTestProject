'use client';

import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Menu, X } from 'lucide-react';

import { AppSidebar } from '@/components/app-sidebar';
import { useAuth } from '@/components/auth-provider';
import { Toaster } from '@/components/ui/sonner';

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  // 登录页与统一身份认证回跳页无需登录态，直接渲染
  const isPublicRoute = pathname === '/login' || pathname.startsWith('/sso/');

  useEffect(() => {
    if (!loading && !user && !isPublicRoute) {
      router.replace('/login');
    }
  }, [loading, user, isPublicRoute, router]);

  // 路由切换后自动收起移动端抽屉
  useEffect(() => {
    setSidebarOpen(false);
  }, [pathname]);

  if (isPublicRoute) {
    return (
      <>
        {children}
        <Toaster position="top-center" />
      </>
    );
  }

  if (loading || !user) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#F8FAFC] text-sm text-slate-500">
        正在加载平台数据...
      </div>
    );
  }

  return (
    <div className="flex h-screen overflow-hidden bg-[#F8FAFC]">
      <div className="hidden shrink-0 md:block">
        <AppSidebar />
      </div>

      {sidebarOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <div
            className="absolute inset-0 bg-slate-900/50"
            onClick={() => setSidebarOpen(false)}
          />
          <div className="relative h-full w-60 shadow-xl">
            <AppSidebar onNavigate={() => setSidebarOpen(false)} />
            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              className="absolute -right-9 top-3 rounded-md bg-slate-800 p-1.5 text-slate-300"
              title="收起菜单"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b border-slate-200 bg-white px-4 md:hidden">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            className="rounded p-1 text-slate-500 hover:bg-slate-100"
            title="打开菜单"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="text-sm font-semibold text-slate-800">TestHub</span>
        </header>
        <div className="flex-1 overflow-y-auto p-4 md:p-6">{children}</div>
      </main>
      <Toaster position="top-center" />
    </div>
  );
}
