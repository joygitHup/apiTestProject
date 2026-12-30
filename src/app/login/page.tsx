'use client';

import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import {
  Activity,
  AlertCircle,
  ArrowRight,
  Bug,
  Eye,
  EyeOff,
  Globe,
  Layers,
  Loader2,
  MousePointerClick,
  PlayCircle,
  ShieldCheck,
} from 'lucide-react';

import { useAuth } from '@/components/auth-provider';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { fetchSsoConfig, startSsoLogin, type SsoConfig } from '@/lib/api';

const highlights = [
  {
    icon: Globe,
    title: '接口资产统一维护',
    description: 'Swagger 导入、在线调试、Mock 规则一处管理',
  },
  {
    icon: MousePointerClick,
    title: 'UI 元素库与步骤编排',
    description: '定位器健康巡检、步骤试运行、多浏览器矩阵',
  },
  {
    icon: PlayCircle,
    title: '双引擎异步执行',
    description: 'pytest 接口 + Playwright UI，Celery 调度与 Allure 报告',
  },
  {
    icon: Activity,
    title: '质量趋势洞察',
    description: '通过率趋势、不稳定用例与基线回归对比',
  },
];

export default function LoginPage() {
  const router = useRouter();
  const { user, login } = useAuth();
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('Admin@123456');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [ssoConfig, setSsoConfig] = useState<SsoConfig | null>(null);
  const [configLoaded, setConfigLoaded] = useState(false);
  const [ssoSubmitting, setSsoSubmitting] = useState(false);
  const [passwordLoginOpen, setPasswordLoginOpen] = useState(false);

  const ssoEnabled = ssoConfig?.enabled === true;
  const forceSso = ssoEnabled && ssoConfig?.force_sso === true;
  // 未启用统一身份认证或强制单点时，直接展示/隐藏管理员登录表单
  const showPasswordForm = !ssoEnabled || (!forceSso && passwordLoginOpen);

  useEffect(() => {
    if (user) router.replace('/');
  }, [user, router]);

  useEffect(() => {
    let cancelled = false;
    fetchSsoConfig()
      .then((config) => {
        if (!cancelled) setSsoConfig(config);
      })
      .catch(() => {
        if (!cancelled) setSsoConfig(null);
      })
      .finally(() => {
        if (!cancelled) setConfigLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // 统一身份认证失败时由后端带回原因，展示后清掉查询参数避免刷新重复提示
  useEffect(() => {
    const message = new URLSearchParams(window.location.search).get('sso_error');
    if (!message) return;
    setError(message);
    window.history.replaceState(null, '', window.location.pathname);
  }, []);

  const handleSsoLogin = async () => {
    setError(null);
    setSsoSubmitting(true);
    try {
      await startSsoLogin();
    } catch (err) {
      setError(err instanceof Error ? err.message : '跳转统一身份认证失败');
      setSsoSubmitting(false);
    }
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username.trim(), password);
    } catch (err) {
      setError(err instanceof Error ? err.message : '登录失败');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen bg-[#F8FAFC] lg:grid-cols-[1.05fr_1fr]">
      {/* 品牌区：沿用侧边栏深色，保持进入系统前后视觉一致 */}
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-[#0F172A] px-12 py-10 lg:flex">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-60"
          style={{
            backgroundImage:
              'linear-gradient(to right, rgba(148,163,184,0.07) 1px, transparent 1px), linear-gradient(to bottom, rgba(148,163,184,0.07) 1px, transparent 1px)',
            backgroundSize: '44px 44px',
          }}
        />
        <div
          aria-hidden
          className="pointer-events-none absolute -left-24 top-1/4 h-72 w-72 rounded-full bg-blue-600/25 blur-3xl"
        />
        <div
          aria-hidden
          className="pointer-events-none absolute -right-20 bottom-0 h-64 w-64 rounded-full bg-emerald-500/10 blur-3xl"
        />

        <div className="relative flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-600">
            <Bug className="h-5 w-5 text-white" />
          </div>
          <div>
            <p className="text-sm font-semibold text-white">TestHub</p>
            <p className="text-[11px] text-slate-500">接口与 UI 自动化测试平台</p>
          </div>
        </div>

        <div className="relative">
          <p className="mb-3 inline-flex items-center gap-1.5 rounded-full border border-slate-700 px-2.5 py-1 text-[11px] text-slate-400">
            <Layers className="h-3 w-3 text-blue-400" />
            接口 · UI · 用例 · 执行 · 报告 全链路闭环
          </p>
          <h2 className="text-2xl font-semibold leading-snug text-white">
            让每一次接口与界面变更
            <br />
            都有据可查
          </h2>
          <p className="mt-3 max-w-md text-[13px] leading-6 text-slate-400">
            从接口维护到 UI 元素治理，从用例编排到异步执行与质量洞察，
            把重复的回归验证交给平台，把判断交回给人。
          </p>

          <ul className="mt-8 space-y-3.5">
            {highlights.map((item) => (
              <li key={item.title} className="flex items-start gap-3">
                <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-slate-700 bg-slate-800/60">
                  <item.icon className="h-3.5 w-3.5 text-blue-400" />
                </span>
                <span>
                  <span className="block text-[13px] font-medium text-slate-200">
                    {item.title}
                  </span>
                  <span className="block text-[11px] text-slate-500">{item.description}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>

        <div className="relative flex flex-wrap items-center gap-x-3 gap-y-1.5 font-mono text-[11px] text-slate-500">
          <span className="inline-flex items-center gap-1">
            <ShieldCheck className="h-3 w-3 text-emerald-400" />
            JWT 静默续期 · 能力码鉴权 · 密钥加密存储
          </span>
          <span className="text-slate-700">/</span>
          <span>Django · DRF · Celery · Playwright · Next.js</span>
        </div>
      </aside>

      {/* 表单区 */}
      <main className="flex items-center justify-center px-4 py-12 sm:px-8">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-600">
              <Bug className="h-5 w-5 text-white" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900">TestHub 平台</p>
              <p className="text-[11px] text-slate-500">接口与 UI 自动化测试平台</p>
            </div>
          </div>

          <h1 className="text-xl font-semibold text-slate-900">登录</h1>
          <p className="mt-1 text-[13px] text-slate-500">
            {ssoEnabled
              ? `使用${ssoConfig?.provider_name ?? '统一身份认证'}账号单点登录平台`
              : '使用平台账号登录，开始管理你的测试资产'}
          </p>

          {error && (
            <div className="mt-5 flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-500" />
              <p className="text-xs leading-5 text-red-600">{error}</p>
            </div>
          )}

          {!configLoaded && (
            <div className="mt-7 flex h-10 items-center justify-center gap-2 rounded-md border border-slate-200 bg-white text-[13px] text-slate-400">
              <Loader2 className="h-4 w-4 animate-spin" />
              正在读取登录方式...
            </div>
          )}

          {configLoaded && ssoEnabled && (
            <div className="mt-7 space-y-2.5">
              <Button
                type="button"
                onClick={handleSsoLogin}
                disabled={ssoSubmitting}
                className="h-10 w-full bg-[#2563EB] text-sm hover:bg-blue-700"
              >
                {ssoSubmitting ? (
                  <>
                    <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                    正在跳转...
                  </>
                ) : (
                  <>
                    <ShieldCheck className="mr-1.5 h-4 w-4" />
                    {ssoConfig?.provider_name ?? '统一身份认证'}登录
                    <ArrowRight className="ml-1.5 h-4 w-4" />
                  </>
                )}
              </Button>
              <p className="text-center text-[11px] leading-5 text-slate-400">
                将跳转至统一身份认证页面完成登录，首次登录自动开通只读账号
              </p>
            </div>
          )}

          {configLoaded && ssoEnabled && !forceSso && !passwordLoginOpen && (
            <button
              type="button"
              onClick={() => setPasswordLoginOpen(true)}
              className="mt-5 w-full text-center text-[12px] text-slate-500 transition-colors hover:text-[#2563EB]"
            >
              使用管理员账号密码登录
            </button>
          )}

          {configLoaded && showPasswordForm && (
            <>
              {ssoEnabled && (
                <div className="mt-6 flex items-center gap-3">
                  <span className="h-px flex-1 bg-slate-200" />
                  <span className="text-[11px] text-slate-400">管理员账号登录</span>
                  <span className="h-px flex-1 bg-slate-200" />
                </div>
              )}

              <form className="mt-5 space-y-4" onSubmit={handleSubmit}>
                <div>
                  <label htmlFor="username" className="text-[13px] font-medium text-slate-700">
                    账号
                  </label>
                  <Input
                    id="username"
                    value={username}
                    onChange={(event) => setUsername(event.target.value)}
                    placeholder="请输入账号"
                    className="mt-1.5 h-10"
                    autoComplete="username"
                    autoFocus
                    required
                  />
                </div>
                <div>
                  <div className="flex items-center justify-between">
                    <label htmlFor="password" className="text-[13px] font-medium text-slate-700">
                      密码
                    </label>
                    <span className="text-[11px] text-slate-400">忘记密码请联系管理员</span>
                  </div>
                  <div className="relative mt-1.5">
                    <Input
                      id="password"
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      placeholder="请输入密码"
                      className="h-10 pr-10"
                      autoComplete="current-password"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((value) => !value)}
                      title={showPassword ? '隐藏密码' : '显示密码'}
                      className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                </div>

                <Button
                  type="submit"
                  className="h-10 w-full bg-[#2563EB] text-sm hover:bg-blue-700"
                  disabled={submitting}
                >
                  {submitting ? (
                    <>
                      <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                      登录中...
                    </>
                  ) : (
                    <>
                      登录
                      <ArrowRight className="ml-1.5 h-4 w-4" />
                    </>
                  )}
                </Button>
              </form>

              <div className="mt-6 flex items-center gap-3">
                <span className="h-px flex-1 bg-slate-200" />
                <span className="text-[11px] text-slate-400">演示账号</span>
                <span className="h-px flex-1 bg-slate-200" />
              </div>
              <p className="mt-3 text-center font-mono text-[11px] text-slate-400">
                admin / Admin@123456
              </p>
            </>
          )}

          <p className="mt-8 text-center text-[11px] text-slate-400">
            登录即表示你已获授权访问该测试平台，操作将记录审计日志
          </p>
        </div>
      </main>
    </div>
  );
}
