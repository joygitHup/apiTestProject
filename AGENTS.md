# AGENTS.md

## 项目概览
接口自动化测试平台（APITest）前端项目，基于 Next.js 16 + React 19 + TypeScript + Tailwind CSS 4 + shadcn/ui。

## 技术栈
- **Framework**: Next.js 16 (App Router, src directory)
- **Core**: React 19
- **Language**: TypeScript 5
- **UI**: shadcn/ui (src/components/ui/)
- **Styling**: Tailwind CSS 4
- **Charts**: Recharts
- **Icons**: Lucide React

## 目录结构
```
src/
├── app/
│   ├── layout.tsx          # 根布局（侧边栏 + 主内容区）
│   ├── page.tsx             # 仪表盘页面
│   ├── globals.css          # 全局样式
│   ├── projects/page.tsx    # 项目管理
│   ├── environments/page.tsx # 环境配置
│   ├── apis/page.tsx        # 接口管理
│   ├── testcases/page.tsx   # 用例编排
│   ├── datasets/page.tsx    # 数据管理
│   ├── suites/page.tsx      # 测试套件
│   ├── runs/page.tsx        # 执行报告
│   ├── notifications/page.tsx # 通知设置
│   └── settings/page.tsx    # 系统设置
├── components/
│   ├── ui/                  # shadcn/ui 组件库
│   ├── app-sidebar.tsx      # 侧边栏导航
│   ├── page-header.tsx      # 页面标题组件
│   └── status-badge.tsx     # 状态标签组件
├── hooks/
└── lib/
    └── utils.ts
```

## 开发命令
- `pnpm dev` - 启动开发服务
- `pnpm build` - 构建生产版本
- `pnpm start` - 启动生产服务
- `pnpm ts-check` - TypeScript 类型检查
- `pnpm lint` - ESLint 检查

## 设计规范
- 深色侧边栏 (#0F172A) + 浅色内容区 (#F8FAFC)
- 主色: #2563EB (蓝色)
- 成功: #10B981, 失败: #EF4444, 警告: #F59E0B
- 代码/路径使用 monospace 字体
- 数据表格紧凑排列，行高 48px
