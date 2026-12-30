'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  LayoutDashboard,
  FolderKanban,
  Server,
  Globe,
  FlaskConical,
  FileText,
  Crosshair,
  Database,
  Layers,
  PlayCircle,
  Bell,
  Settings,
  Bug,
  LogOut,
  UserRound,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { useAuth } from '@/components/auth-provider';
import { useProjects } from '@/components/project-provider';

const navItems = [
  { href: '/', label: '仪表盘', icon: LayoutDashboard },
  { href: '/projects', label: '项目管理', icon: FolderKanban },
  { href: '/environments', label: '环境配置', icon: Server },
  { href: '/apis', label: '接口管理', icon: Globe },
  { href: '/mock-rules', label: 'Mock 规则', icon: FlaskConical },
  { href: '/testcases', label: '用例编排', icon: FileText },
  { href: '/ui-elements', label: 'UI 元素库', icon: Crosshair },
  { href: '/datasets', label: '数据管理', icon: Database },
  { href: '/suites', label: '测试套件', icon: Layers },
  { href: '/runs', label: '执行报告', icon: PlayCircle },
];

const bottomItems = [
  { href: '/profile', label: '个人中心', icon: UserRound },
  { href: '/notifications', label: '通知设置', icon: Bell },
  { href: '/settings', label: '系统设置', icon: Settings },
];

export function AppSidebar({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const { projects, selectedId, setSelectedId, loading } = useProjects();

  const isActive = (href: string) => {
    if (href === '/') return pathname === '/';
    return pathname.startsWith(href);
  };

  return (
    <aside className="flex h-full w-60 flex-col border-r border-slate-800 bg-[#0F172A]">
      {/* Logo */}
      <div className="flex h-14 items-center gap-2.5 border-b border-slate-800 px-5">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600">
          <Bug className="h-4.5 w-4.5 text-white" />
        </div>
        <div>
          <h1 className="text-sm font-semibold text-white">TestHub</h1>
          <p className="text-[10px] text-slate-500">接口 &amp; UI 自动化</p>
        </div>
      </div>

      {/* Project Selector */}
      <div className="border-b border-slate-800 px-3 py-3">
        <div className="mb-1 flex items-center gap-1.5 px-1 text-[10px] text-slate-500">
          <FolderKanban className="h-3 w-3 text-blue-400" />
          当前项目
        </div>
        <select
          value={selectedId ?? ''}
          onChange={(event) => setSelectedId(Number(event.target.value))}
          disabled={loading || projects.length === 0}
          className="w-full rounded-md border border-slate-700 bg-slate-800/60 px-3 py-2 text-sm text-slate-300 outline-none transition-colors hover:bg-slate-800 focus:border-blue-500 disabled:cursor-not-allowed disabled:text-slate-500"
        >
          {projects.length === 0 && <option value="">暂无项目</option>}
          {projects.map((project) => (
            <option key={project.id} value={project.id} className="bg-slate-800">
              {project.name}
            </option>
          ))}
        </select>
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
              onClick={onNavigate}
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
      <div className="space-y-0.5 border-t border-slate-800 px-3 py-3">
        {bottomItems.map((item) => {
          const Icon = item.icon;
          const active = isActive(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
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
        <div className="flex items-center gap-2.5 rounded-md px-2 py-1.5">
          <Link
            href="/profile"
            onClick={onNavigate}
            title="个人中心"
            className="flex min-w-0 flex-1 items-center gap-2.5 rounded-md p-1 transition-colors hover:bg-slate-800/60"
          >
            <div className="flex h-7 w-7 items-center justify-center rounded-full bg-blue-600 text-xs font-medium text-white">
              {(user?.display_name || user?.username || '管').slice(0, 1)}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[13px] font-medium text-slate-300">
                {user?.display_name || user?.username || '未登录'}
              </p>
              <p className="truncate text-[11px] text-slate-500">
                {user?.role_name || user?.email || '平台用户'}
              </p>
            </div>
          </Link>
          <button
            type="button"
            onClick={logout}
            title="退出登录"
            className="rounded p-1 text-slate-500 transition-colors hover:bg-slate-800 hover:text-red-400"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </aside>
  );
}
