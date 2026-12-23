'use client';

import { useMemo, useState } from 'react';
import {
  Plus,
  Search,
  Users,
  Globe,
  Clock,
  FileText,
  Server,
  Pencil,
  Trash2,
  UserPlus,
  X,
} from 'lucide-react';
import { toast } from 'sonner';

import { EmptyState, ErrorState, LoadingState } from '@/components/data-state';
import { DataPagination } from '@/components/data-pagination';
import { useConfirm } from '@/components/confirm-provider';
import { PageHeader } from '@/components/page-header';
import { StatusBadge } from '@/components/status-badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { useProjects } from '@/components/project-provider';
import { useApi } from '@/hooks/use-api';
import { useCapability } from '@/lib/capability';
import { apiRequest, type Paginated } from '@/lib/api';
import { formatRelative } from '@/lib/format';
import type { Project, ProjectMember } from '@/lib/types';

interface CandidateUser {
  id: number;
  username: string;
  display_name: string;
}

const memberRoles = [
  { value: 'owner', label: '负责人' },
  { value: 'maintainer', label: '维护者' },
  { value: 'member', label: '成员' },
  { value: 'viewer', label: '只读' },
];

const emptyForm = { name: '', code: '', description: '', status: 'active' };
const emptyMemberForm = { user: '', role: 'member' };

export default function ProjectsPage() {
  const can = useCapability();
  const canWrite = can('project:write');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(12);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [memberProject, setMemberProject] = useState<Project | null>(null);
  const [memberForm, setMemberForm] = useState(emptyMemberForm);
  const [memberSaving, setMemberSaving] = useState(false);
  const [memberPage, setMemberPage] = useState(1);
  const [memberSearch, setMemberSearch] = useState('');
  const { refresh: refreshProjects, selectedId, setSelectedId } = useProjects();
  const confirm = useConfirm();

  const query = `/projects/?page=${page}&page_size=${pageSize}${
    search ? `&search=${encodeURIComponent(search)}` : ''
  }`;
  const { data, loading, error, refresh } = useApi<Paginated<Project>>(query);
  const memberQuery = useMemo(() => {
    if (!memberProject) return null;
    const params = new URLSearchParams({ page: String(memberPage), page_size: '10' });
    if (memberSearch) params.set('search', memberSearch);
    return `/projects/${memberProject.id}/members/?${params.toString()}`;
  }, [memberProject, memberPage, memberSearch]);
  const memberApi = useApi<Paginated<ProjectMember>>(memberQuery);
  const candidateApi = useApi<CandidateUser[]>(
    memberProject ? `/projects/${memberProject.id}/candidate-users/` : null
  );

  const projects = data?.results ?? [];

  const openCreate = () => {
    setEditingId(null);
    setForm({
      ...emptyForm,
      code: `PRJ-${Date.now().toString().slice(-6)}`,
    });
    setOpen(true);
  };

  const openEdit = (project: Project) => {
    setEditingId(project.id);
    setForm({
      name: project.name,
      code: project.code,
      description: project.description,
      status: project.status,
    });
    setOpen(true);
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    try {
      if (editingId) {
        await apiRequest(`/projects/${editingId}/`, { method: 'PATCH', body: form });
        toast.success('项目已更新');
      } else {
        await apiRequest('/projects/', { method: 'POST', body: form });
        toast.success('项目创建成功');
      }
      setOpen(false);
      refresh();
      refreshProjects();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (project: Project) => {
    const confirmed = await confirm({
      title: '删除项目',
      description: `确认删除项目「${project.name}」？其接口、用例、环境、执行记录将一并删除，且不可恢复。`,
      confirmText: '删除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/projects/${project.id}/`, { method: 'DELETE' });
      toast.success('项目已删除');
      if (selectedId === project.id) setSelectedId(0);
      refresh();
      refreshProjects();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const openMembers = (project: Project) => {
    setMemberProject(project);
    setMemberForm(emptyMemberForm);
    setMemberPage(1);
    setMemberSearch('');
  };

  const handleAddMember = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!memberProject || !memberForm.user) return;
    setMemberSaving(true);
    try {
      await apiRequest(`/projects/${memberProject.id}/members/`, {
        method: 'POST',
        body: { user: Number(memberForm.user), role: memberForm.role },
      });
      toast.success('成员已添加');
      setMemberForm(emptyMemberForm);
      memberApi.refresh();
      candidateApi.refresh();
      refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '添加失败');
    } finally {
      setMemberSaving(false);
    }
  };

  const handleRemoveMember = async (member: ProjectMember) => {
    if (!memberProject) return;
    const confirmed = await confirm({
      title: '移除项目成员',
      description: `确认移除成员「${member.user_detail?.display_name || member.user}」？`,
      confirmText: '移除',
    });
    if (!confirmed) return;
    try {
      await apiRequest(`/projects/${memberProject.id}/members/${member.user}/`, {
        method: 'DELETE',
      });
      toast.success('成员已移除');
      memberApi.refresh();
      candidateApi.refresh();
      refresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '移除失败');
    }
  };

  const members = memberApi.data?.results ?? [];
  const candidates = candidateApi.data ?? [];

  return (
    <div>
      <PageHeader
        title="项目管理"
        description="管理测试项目，项目间接口、用例、数据隔离"
        actions={
          canWrite ? (
            <Button size="sm" onClick={openCreate}>
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              新建项目
            </Button>
          ) : null
        }
      />

      <div className="mb-4">
        <div className="relative w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="搜索项目..."
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            className="pl-9"
          />
        </div>
      </div>

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={refresh} />
      ) : projects.length === 0 ? (
        <EmptyState message="暂无项目" hint="点击右上角新建项目开始使用" />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {projects.map((project) => (
            <div
              key={project.id}
              className="group rounded-lg border border-slate-200 bg-white p-5 transition-all hover:border-blue-200 hover:shadow-sm"
            >
              <div className="flex items-start justify-between">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50">
                  <Globe className="h-5 w-5 text-blue-600" />
                </div>
                {project.status === 'active' ? (
                  <StatusBadge variant="success">活跃</StatusBadge>
                ) : (
                  <StatusBadge variant="default">已归档</StatusBadge>
                )}
              </div>
              <h3 className="mt-3 text-sm font-semibold text-slate-900">{project.name}</h3>
              <p className="mt-1 line-clamp-2 text-xs text-slate-500">
                {project.description || '暂无描述'}
              </p>

              <div className="mt-4 flex items-center gap-4 text-xs text-slate-500">
                <span className="flex items-center gap-1">
                  <Globe className="h-3 w-3" />
                  {project.api_count} 接口
                </span>
                <span className="flex items-center gap-1">
                  <FileText className="h-3 w-3" />
                  {project.case_count} 用例
                </span>
                <span className="flex items-center gap-1">
                  <Users className="h-3 w-3" />
                  {project.member_count} 成员
                </span>
              </div>

              <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3">
                <span className="flex items-center gap-1 text-[11px] text-slate-400">
                  <Clock className="h-3 w-3" />
                  更新于 {formatRelative(project.updated_at)}
                </span>
                <span className="flex items-center gap-1 text-[11px] text-slate-400">
                  <Server className="h-3 w-3" />
                  {project.environment_count} 个环境
                </span>
              </div>

              <div className="mt-3 flex items-center justify-end gap-1 border-t border-slate-100 pt-3">
                <button
                  type="button"
                  onClick={() => openMembers(project)}
                  className="flex items-center gap-1 rounded px-2 py-1 text-[11px] text-slate-500 hover:bg-slate-100 hover:text-slate-700"
                >
                  <Users className="h-3 w-3" />
                  成员
                </button>
                <button
                  type="button"
                  onClick={() => openEdit(project)}
                  className="flex items-center gap-1 rounded px-2 py-1 text-[11px] text-blue-600 hover:bg-blue-50"
                >
                  <Pencil className="h-3 w-3" />
                  编辑
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(project)}
                  className="flex items-center gap-1 rounded px-2 py-1 text-[11px] text-red-500 hover:bg-red-50"
                >
                  <Trash2 className="h-3 w-3" />
                  删除
                </button>
              </div>
            </div>
          ))}
          </div>
          <DataPagination
            page={data?.page ?? page}
            pageSize={data?.page_size ?? pageSize}
            total={data?.count ?? 0}
            totalPages={data?.total_pages ?? 1}
            onPageChange={setPage}
            onPageSizeChange={(size) => {
              setPageSize(size);
              setPage(1);
            }}
          />
        </>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editingId ? '编辑项目' : '新建项目'}</DialogTitle>
          </DialogHeader>
          <form className="space-y-4 pt-2" onSubmit={handleSubmit}>
            <div>
              <label className="text-sm font-medium text-slate-700">项目名称</label>
              <Input
                placeholder="输入项目名称"
                className="mt-1.5"
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
                required
              />
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">项目编码</label>
              <Input
                placeholder="如: PRJ-001"
                className="mt-1.5 font-mono"
                value={form.code}
                onChange={(event) => setForm({ ...form, code: event.target.value })}
                required
              />
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">项目描述</label>
              <Input
                placeholder="输入项目描述"
                className="mt-1.5"
                value={form.description}
                onChange={(event) => setForm({ ...form, description: event.target.value })}
              />
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700">项目状态</label>
              <select
                className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                value={form.status}
                onChange={(event) => setForm({ ...form, status: event.target.value })}
              >
                <option value="active">活跃</option>
                <option value="archived">已归档</option>
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setOpen(false)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={saving}>
                {saving ? '保存中...' : editingId ? '保存' : '创建'}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(memberProject)} onOpenChange={(value) => !value && setMemberProject(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>项目成员 · {memberProject?.name}</DialogTitle>
          </DialogHeader>
          <div className="space-y-4 pt-2">
            <form className="flex items-end gap-2" onSubmit={handleAddMember}>
              <div className="flex-1">
                <label className="text-xs font-medium text-slate-600">选择成员</label>
                <select
                  className="mt-1 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                  value={memberForm.user}
                  onChange={(event) =>
                    setMemberForm({ ...memberForm, user: event.target.value })
                  }
                  required
                >
                  <option value="">请选择平台用户</option>
                  {candidates.map((candidate) => (
                    <option key={candidate.id} value={candidate.id}>
                      {candidate.display_name || candidate.username}（{candidate.username}）
                    </option>
                  ))}
                </select>
              </div>
              <div className="w-32">
                <label className="text-xs font-medium text-slate-600">项目角色</label>
                <select
                  className="mt-1 w-full rounded-md border border-slate-200 px-3 py-2 text-sm"
                  value={memberForm.role}
                  onChange={(event) =>
                    setMemberForm({ ...memberForm, role: event.target.value })
                  }
                >
                  {memberRoles.map((role) => (
                    <option key={role.value} value={role.value}>
                      {role.label}
                    </option>
                  ))}
                </select>
              </div>
              <Button type="submit" size="sm" disabled={memberSaving}>
                <UserPlus className="mr-1 h-3.5 w-3.5" />
                添加
              </Button>
            </form>

            <div className="relative">
              <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <Input
                placeholder="搜索成员姓名或账号..."
                className="h-8 pl-8 text-xs"
                value={memberSearch}
                onChange={(event) => {
                  setMemberSearch(event.target.value);
                  setMemberPage(1);
                }}
              />
            </div>

            {memberApi.loading ? (
              <LoadingState label="加载成员..." />
            ) : memberApi.error ? (
              <ErrorState message={memberApi.error} onRetry={memberApi.refresh} />
            ) : members.length === 0 ? (
              <EmptyState message="暂无项目成员" />
            ) : (
              <div className="divide-y divide-slate-100 rounded-md border border-slate-200">
                {members.map((member) => (
                  <div key={member.id} className="flex items-center gap-3 px-3 py-2.5">
                    <div className="flex h-7 w-7 items-center justify-center rounded-full bg-blue-100 text-xs font-medium text-blue-700">
                      {(member.user_detail?.display_name || member.user_detail?.username || '用').slice(0, 1)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm text-slate-700">
                        {member.user_detail?.display_name || member.user_detail?.username || `用户 #${member.user}`}
                      </p>
                      <p className="text-[11px] text-slate-400">
                        {memberRoles.find((role) => role.value === member.role)?.label || member.role}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleRemoveMember(member)}
                      className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                      title="移除成员"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
            <DataPagination
              page={memberApi.data?.page ?? memberPage}
              pageSize={memberApi.data?.page_size ?? 10}
              total={memberApi.data?.count ?? 0}
              totalPages={memberApi.data?.total_pages ?? 1}
              onPageChange={setMemberPage}
              className="mt-0 rounded-none border-0 border-t border-slate-100 px-0"
            />
            <p className="text-[11px] text-slate-400">
              提示：项目负责人默认拥有全部项目权限，平台管理员可管理所有项目。
            </p>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
