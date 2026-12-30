/**
 * 后端 API 客户端：统一 JWT 注入、分页查询与错误处理。
 */
export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://127.0.0.1:8000/api/v1';

export interface Paginated<T> {
  count: number;
  page: number;
  page_size: number;
  total_pages: number;
  results: T[];
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  formData?: FormData;
  params?: Record<string, string | number | boolean | null | undefined>;
}

const ACCESS_KEY = 'apitest_access';
const REFRESH_KEY = 'apitest_refresh';

export const tokenStore = {
  get access(): string | null {
    if (typeof window === 'undefined') return null;
    return window.localStorage.getItem(ACCESS_KEY);
  },
  get refresh(): string | null {
    if (typeof window === 'undefined') return null;
    return window.localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh?: string) {
    if (typeof window === 'undefined') return;
    window.localStorage.setItem(ACCESS_KEY, access);
    if (refresh) window.localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    if (typeof window === 'undefined') return;
    window.localStorage.removeItem(ACCESS_KEY);
    window.localStorage.removeItem(REFRESH_KEY);
  },
};

export class ApiError extends Error {
  status: number;

  detail: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

function buildUrl(path: string, params?: RequestOptions['params']) {
  const search = new URLSearchParams();
  Object.entries(params ?? {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value));
    }
  });
  const query = search.toString();
  return `${API_BASE}${path}${query ? `?${query}` : ''}`;
}

function extractMessage(payload: unknown): string {
  if (!payload || typeof payload !== 'object') return '请求失败';
  const data = payload as { message?: unknown; detail?: unknown };
  if (typeof data.message === 'string' && data.message) return data.message;
  if (typeof data.detail === 'string') return data.detail;
  if (data.detail && typeof data.detail === 'object') {
    const detail = data.detail as Record<string, unknown>;
    for (const value of Object.values(detail)) {
      if (typeof value === 'string') return value;
      if (Array.isArray(value) && typeof value[0] === 'string') return value[0];
    }
  }
  return '请求失败';
}

function handleUnauthorized(path: string) {
  if (typeof window === 'undefined') return;
  if (path.startsWith('/auth/login')) return;
  tokenStore.clear();
  if (window.location.pathname !== '/login') {
    window.location.href = '/login';
  }
}

let refreshing: Promise<string | null> | null = null;

/** 使用 refresh 令牌换取新的 access（后端开启轮换，会返回新的 refresh）。 */
async function requestRefresh(): Promise<string | null> {
  const refresh = tokenStore.refresh;
  if (!refresh) return null;
  try {
    const response = await fetch(`${API_BASE}/auth/refresh/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh }),
    });
    if (!response.ok) return null;
    const payload = (await response.json()) as { access?: string; refresh?: string };
    if (!payload.access) return null;
    tokenStore.set(payload.access, payload.refresh);
    return payload.access;
  } catch {
    return null;
  }
}

/** 并发请求同时 401 时只发起一次刷新，其余请求复用同一结果。 */
function refreshAccessToken(): Promise<string | null> {
  if (!refreshing) {
    refreshing = requestRefresh().finally(() => {
      refreshing = null;
    });
  }
  return refreshing;
}

/** 登出：拉黑 refresh 令牌后再清理本地登录态。 */
export async function logoutSession(): Promise<void> {
  const refresh = tokenStore.refresh;
  const access = tokenStore.access;
  if (refresh && access) {
    try {
      await fetch(`${API_BASE}/auth/logout/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${access}`,
        },
        body: JSON.stringify({ refresh }),
      });
    } catch {
      // 后端不可达时仍然允许本地退出
    }
  }
  tokenStore.clear();
}

function buildHeaders(token: string | null, formData?: FormData) {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (!formData) headers['Content-Type'] = 'application/json';
  return headers;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const { method = 'GET', body, formData, params } = options;
  const url = buildUrl(path, params);
  const requestBody = formData ?? (body === undefined ? undefined : JSON.stringify(body));

  const send = (token: string | null) =>
    fetch(url, {
      method,
      headers: buildHeaders(token, formData),
      body: requestBody,
    });

  let response: Response;
  try {
    response = await send(tokenStore.access);
    if (response.status === 401 && !path.startsWith('/auth/login')) {
      const fresh = await refreshAccessToken();
      if (fresh) response = await send(fresh);
    }
  } catch {
    throw new ApiError('无法连接后端服务，请确认 backend 已启动（127.0.0.1:8000）', 0);
  }

  if (response.status === 401) {
    handleUnauthorized(path);
    throw new ApiError('登录状态已失效，请重新登录', 401);
  }

  const payload = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(extractMessage(payload), response.status, payload);
  }
  return payload as T;
}

export interface SsoConfig {
  enabled: boolean;
  provider_name: string;
  force_sso: boolean;
  auto_create_user: boolean;
}

/** 登录页读取统一身份认证开关（无需登录态）。 */
export function fetchSsoConfig(): Promise<SsoConfig> {
  return apiRequest<SsoConfig>('/auth/sso/config/');
}

/** 发起统一身份认证：由后端生成带 PKCE 的授权地址后整页跳转。 */
export async function startSsoLogin(nextPath?: string): Promise<void> {
  const next = nextPath ?? `${window.location.pathname}${window.location.search}`;
  const data = await apiRequest<{ authorize_url: string }>('/auth/sso/authorize/', {
    params: { origin: window.location.origin, next },
  });
  window.location.assign(data.authorize_url);
}

/** 以登录态拉取二进制资源（如失败截图/录屏），返回可直接预览的临时地址。 */
export async function fetchObjectUrl(path: string): Promise<string> {
  const url = `${API_BASE}${path}`;
  const send = (token: string | null) => fetch(url, { headers: buildHeaders(token) });

  let response: Response;
  try {
    response = await send(tokenStore.access);
    if (response.status === 401) {
      const fresh = await refreshAccessToken();
      if (fresh) response = await send(fresh);
    }
  } catch {
    throw new ApiError('无法连接后端服务，请确认 backend 已启动', 0);
  }
  if (response.status === 401) handleUnauthorized(path);
  if (!response.ok) {
    throw new ApiError('产物加载失败', response.status);
  }
  return URL.createObjectURL(await response.blob());
}

export async function downloadFile(path: string, filename: string): Promise<void> {  const url = `${API_BASE}${path}`;
  const send = (token: string | null) =>
    fetch(url, { headers: buildHeaders(token) });

  let response: Response;
  try {
    response = await send(tokenStore.access);
    if (response.status === 401) {
      const fresh = await refreshAccessToken();
      if (fresh) response = await send(fresh);
    }
  } catch {
    throw new ApiError('无法连接后端服务，请确认 backend 已启动', 0);
  }
  if (response.status === 401) handleUnauthorized(path);
  if (!response.ok) {
    throw new ApiError('文件下载失败', response.status);
  }
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}
