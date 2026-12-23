import type { Metadata } from 'next';
import './globals.css';
import { AppShell } from '@/components/app-shell';
import { AuthProvider } from '@/components/auth-provider';
import { ConfirmProvider } from '@/components/confirm-provider';
import { ProjectProvider } from '@/components/project-provider';

export const metadata: Metadata = {
  title: 'APITest - 接口自动化测试平台',
  description: '基于 pytest + requests + allure 的接口自动化测试平台',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body className="antialiased">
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
