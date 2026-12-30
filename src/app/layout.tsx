import type { Metadata } from 'next';
import './globals.css';
import { AppShell } from '@/components/app-shell';
import { AuthProvider } from '@/components/auth-provider';
import { ConfirmProvider } from '@/components/confirm-provider';
import { ProjectProvider } from '@/components/project-provider';

export const metadata: Metadata = {
  title: 'TestHub - 接口与 UI 自动化测试平台',
  description: '基于 pytest + Playwright + requests + allure 的接口与 UI 自动化测试平台',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      {/* 浏览器扩展会在水合前向 body 注入属性（如 mpa-*），抑制该节点的水合差异告警 */}
      <body className="antialiased" suppressHydrationWarning>
        <AuthProvider>
          <ConfirmProvider>
            <ProjectProvider>
              <AppShell>{children}</AppShell>
            </ProjectProvider>
          </ConfirmProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
