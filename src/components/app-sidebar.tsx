'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  LayoutDashboard,
  FolderKanban,
  Server,
  Globe,
  FileText,
  Database,
  Layers,
  PlayCircle,
  Bell,
  Settings,
  Bug,
  ChevronDown,
} from 'lucide-react';
import { cn } from '@/lib/utils';

const navItems = [
  { href: '/', label: '仪表盘', icon: LayoutDashboard },
  { href: '/projects', label: '项目管理', icon: FolderKanban },
  { href: '/environments', label: '环境配置', icon: Server },
  { href: '/apis', label: '接口管理', icon: Globe },
  { href: '/testcases', label: '用例编排', icon: FileText },
  { href: '/datasets', label: '数据管理', icon: Database },
  { href: '/suites', label: '测试套件', icon: Layers },
  { href: '/runs', label: '执行报告', icon: PlayCircle },
];

const bottomItems = [
  { href: '/notifications', label: '通知设置', icon: Bell },
  { href: '/settings', label: '系统设置', icon: Settings },
];

export function AppSidebar() {
  const pathname = usePathname();

  const isActive = (href: string) => {
    if (href === '/') return pathname === '/';
    return pathname.startsWith(href);
  };

  return (
    <aside className="flex h-screen w-60 flex-col border-r border-slate-800 bg-[#0F172A]">
      {/* Logo */}
      <div className="flex h-14 items-center gap-2.5 border-b border-slate-800 px-5">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600">
          <Bug className="h-4.5 w-4.5 text-white" />
        </div>
        <div>
          <h1 className="text-sm font-semibold text-white">APITest</h1>
          <p className="text-[10px] text-slate-500">接口自动化测试平台</p>
        </div>
      </div>

      {/* Project Selector */}
      <div className="border-b border-slate-800 px-3 py-3">
        <button className="flex w-full items-center justify-between rounded-md bg-slate-800/60 px-3 py-2 text-sm text-slate-300 transition-colors hover:bg-slate-800">
          <span className="flex items-center gap-2">
            <FolderKanban className="h-4 w-4 text-blue-400" />
            <span>电商交易系统</span>
          </span>
          <ChevronDown className="h-3.5 w-3.5 text-slate-500" />
        </button>
      </div>

      {/* Main Navigation */}
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-3">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = isActive(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                'flex items-center gap-2.5 rounded-md px-3 py-2 text-[13px] font-medium transition-colors',
                active
                  ? 'bg-blue-600/15 text-blue-400'
                  : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
              )}
            >
              <Icon className={cn('h-4 w-4', active ? 'text-blue-400' : 'text-slate-500')} />
              {item.label}
            </Link>
          );
        })}
      </nav>

      {/* Bottom Navigation */}
      <div className="border-t border-slate-800 px-3 py-3 space-y-0.5">
        {bottomItems.map((item) => {
          const Icon = item.icon;
          const active = isActive(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                'flex items-center gap-2.5 rounded-md px-3 py-2 text-[13px] font-medium transition-colors',
                active
                  ? 'bg-blue-600/15 text-blue-400'
                  : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
              )}
            >
              <Icon className={cn('h-4 w-4', active ? 'text-blue-400' : 'text-slate-500')} />
              {item.label}
            </Link>
          );
        })}
      </div>

      {/* User */}
      <div className="border-t border-slate-800 px-3 py-3">
        <div className="flex items-center gap-2.5 rounded-md px-3 py-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-full bg-blue-600 text-xs font-medium text-white">
            管
          </div>
          <div className="flex-1 min-w-0">
            <p className="truncate text-[13px] font-medium text-slate-300">管理员</p>
            <p className="truncate text-[11px] text-slate-500">admin@company.com</p>
          </div>
        </div>
      </div>
    </aside>
  );
}
