'use client';

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';

import { useAuth } from '@/components/auth-provider';
import { useApi } from '@/hooks/use-api';
import type { Paginated } from '@/lib/api';
import type { Project } from '@/lib/types';

const STORAGE_KEY = 'apitest_project_id';

interface ProjectContextValue {
  projects: Project[];
  selectedId: number | null;
  selected: Project | null;
  loading: boolean;
  setSelectedId: (id: number) => void;
  refresh: () => void;
}

const ProjectContext = createContext<ProjectContextValue | null>(null);

export function ProjectProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const { data, loading, refresh } = useApi<Paginated<Project>>(
    user ? '/projects/?page_size=200' : null
  );
  const projects = useMemo(() => data?.results ?? [], [data]);
  const [selectedId, setSelectedIdState] = useState<number | null>(null);

  useEffect(() => {
    if (projects.length === 0) {
      setSelectedIdState(null);
      return;
    }
    const stored = Number(window.localStorage.getItem(STORAGE_KEY));
    const currentValid = selectedId !== null && projects.some((p) => p.id === selectedId);
    if (currentValid) return;
    const next = projects.find((p) => p.id === stored)?.id ?? projects[0].id;
    setSelectedIdState(next);
    window.localStorage.setItem(STORAGE_KEY, String(next));
  }, [projects, selectedId]);

  const setSelectedId = useCallback((id: number) => {
    setSelectedIdState(id);
    window.localStorage.setItem(STORAGE_KEY, String(id));
  }, []);

  const selected = projects.find((p) => p.id === selectedId) ?? null;

  return (
    <ProjectContext.Provider
      value={{ projects, selectedId, selected, loading, setSelectedId, refresh }}
    >
      {children}
    </ProjectContext.Provider>
  );
}

export function useProjects() {
  const context = useContext(ProjectContext);
  if (!context) {
    throw new Error('useProjects 必须在 ProjectProvider 内使用');
  }
  return context;
}
