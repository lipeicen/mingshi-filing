const API_BASE = '/api';

export interface CaseRow {
  id: number;
  case_no: string;
  case_type: string;
  court_name: string;
  court_province: string;
  case_reason: string;
  claim_amount: number;
  applicant_name: string;
  applicant_nature: string;
  respondent_name: string;
  status: number;
  status_label: string;
  filing_status: string | null;
  created_at: string;
}

export interface PlatformFilingItem {
  platform_id: string;
  ajlb: string;
  ajmc: string;
  cajlx: string;
  fymc: string;
  laay: string;
  dsrMc: string;
  tjsj: string;
  zt: string;
  zt_text: string;
  shyj: string;
}

export interface PlatformPreserveItem {
  platform_id: string;
  sqbh: string;
  fymc: string;
  sqrxm: string;
  dsrxm: string;
  bqlb: string;
  bqlb_text: string;
  bqlx: string;
  bqlx_text: string;
  bqje: number | null;
  bqah: string;
  cjsj: string;
  larq: string;
  zt: string;
  zt_text: string;
  shyj: string;
}

export interface Stats {
  total: number;
  by_status: Record<string, number>;
  agents: number;
  files: number;
  provinces: number;
  by_province: { province: string; count: number }[];
}

export interface CaseListResp {
  total: number;
  page: number;
  size: number;
  items: CaseRow[];
}

export interface CaseDetail {
  case: Record<string, unknown> & { status_label: string };
  agents: Record<string, unknown>[];
  files: Record<string, unknown>[];
}

export interface ImportResult {
  ok: boolean;
  dry?: boolean;
  errors?: string[];
  cases?: PreviewCase[] | null;
  saved_as?: string;
  imported?: { case_no: string; id: number }[];
  updated?: string[];
  log?: string;
}

export interface PreviewCase {
  case_no?: string;
  court_name?: string;
  court_province?: string;
  case_cause?: string;
  amount?: number;
  plaintiff?: { name?: string };
  defendant?: { name?: string };
  agents?: unknown[];
  documents?: unknown[];
}

export interface FilesUploadResult {
  ok: boolean;
  saved: { name: string; path: string; size: number; category: string }[];
  rejected: { name: string; reason: string }[];
}

export interface UploadedFile {
  name: string;
  path: string;
  size: number;
  category: string;
}

export const DOC_CATEGORIES = ['起诉状', '身份证明', '证据', '委托书', '送达地址确认书', '其他'];

/** 按文件名关键词推断默认类别（与服务端一致） */
export function inferCategory(filename: string): string {
  const low = filename.toLowerCase();
  const rules: [string, string][] = [
    ['起诉状', '起诉状'], ['complaint', '起诉状'],
    ['身份证明', '身份证明'], ['身份证', '身份证明'],
    ['证据', '证据'], ['evidence', '证据'],
    ['委托', '委托书'], ['authorization', '委托书'],
    ['送达', '送达地址确认书'], ['service', '送达地址确认书'],
    ['_id', '身份证明'],
  ];
  for (const [kw, t] of rules) if (low.includes(kw) || filename.includes(kw)) return t;
  return '证据';
}

/** 文件夹上传：类别优先取文件所在的类别子文件夹名，其次按文件名推断 */
export function categoryFromPath(file: File): string {
  const rel = (file as File & { webkitRelativePath?: string }).webkitRelativePath || '';
  const dirs = rel.split('/').slice(0, -1);
  for (const d of dirs) {
    if (DOC_CATEGORIES.includes(d)) return d;
  }
  return inferCategory(file.name);
}

export interface RunCaseResult {
  case_no: string;
  status: string;
  message: string;
  court_name: string;
  case_cause: string;
  amount: number;
  parties_count: number;
  documents_count: number;
  duration_seconds: number;
  submitted_at: string;
}

export interface RunMeta {
  id: string;
  case_nos: string[];
  started_at: string;
  finished_at: string | null;
  status: 'running' | 'success' | 'failed' | 'cancelled' | 'interrupted';
  returncode: number | null;
  results?: string[];
  cases?: RunCaseResult[];
  current_case?: string | null;
  total_cases?: number;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const token = localStorage.getItem('admin_token') || '';
  const headers = new Headers(init?.headers);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (res.status === 401 && !path.startsWith('/auth/login')) {
    localStorage.removeItem('admin_token');
    if (!location.pathname.startsWith('/login')) location.href = '/login';
    throw new Error('未登录或登录已过期');
  }
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      msg = body.detail || msg;
    } catch { /* ignore */ }
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return res.json() as Promise<T>;
}

/** 带登录态打开/下载材料文件（新标签页在线预览 PDF 等） */
export async function openCaseFile(id: number, fallbackName: string) {
  const token = localStorage.getItem('admin_token') || '';
  const res = await fetch(`${API_BASE}/case-files/${id}/download`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try { msg = (await res.json()).detail || msg; } catch { /* ignore */ }
    throw new Error(msg);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.target = '_blank';
  a.rel = 'noopener';
  // 浏览器能预览的（pdf/图片）直接开新标签；不能预览的触发下载
  const ext = (fallbackName.split('.').pop() || '').toLowerCase();
  if (!['pdf', 'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp', 'txt'].includes(ext)) {
    a.download = fallbackName;
  }
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

export interface AdminInfo {
  id: number;
  username: string;
  display_name: string;
  bound_court_user_id: number | null;
  bound_court_account?: string | null;
  is_super?: boolean;
}

export interface AdminUser {
  id: number;
  username: string;
  display_name: string;
  is_active: number;
  is_super?: boolean;
  created_at: string;
  bound_court_user_id: number | null;
  bound_court_account?: string | null;
}

export interface CourtAccount {
  id: number;
  username: string;
  username_masked: string;
  user_type: string;
  is_active: number;
  created_at: string;
  bound_admins: number;
}

export interface PreserveCaseRow {
  id: number;
  case_no: string;
  case_name: string;
  preserve_category: string | null;
  preserve_amount: number;
  court_name: string;
  applicant_name: string;
  respondent_name: string;
  guarantee_type: string | null;
  status: number;
  status_label: string;
  property_count: number;
  file_count: number;
  created_at: string;
}

export interface PreserveCaseDetail {
  case: Record<string, unknown> & { status_label: string };
  properties: Record<string, unknown>[];
  files: Record<string, unknown>[];
  agents: Record<string, unknown>[];
}

export interface PreservePreviewCase {
  case_no: string;
  case_name: string;
  court_name: string;
  applicant_name: string;
  respondent_name: string;
  preserve_amount: number;
  guarantee_type: string;
  properties: number;
  agents: number;
  exists: boolean;
}

export interface PreserveImportResult {
  ok: boolean;
  dry?: boolean;
  cases?: PreservePreviewCase[];
  created?: string[];
  updated?: string[];
  failed?: string[];
  errors?: string[];
}

export const api = {
  health: () => req<{ ok: boolean; error?: string }>('/health'),
  stats: () => req<Stats>('/stats'),
  cases: (params: { status?: number; q?: string; page?: number; size?: number }) => {
    const sp = new URLSearchParams();
    if (params.status !== undefined && params.status !== null) sp.set('status', String(params.status));
    if (params.q) sp.set('q', params.q);
    sp.set('page', String(params.page ?? 1));
    sp.set('size', String(params.size ?? 20));
    return req<CaseListResp>(`/cases?${sp}`);
  },
  caseDetail: (id: number) => req<CaseDetail>(`/cases/${id}`),
  updateStatus: (id: number, status: number) =>
    req<{ ok: boolean }>(`/cases/${id}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status }),
    }),
  importCases: (file: File, dry = false) => {
    const fd = new FormData();
    fd.append('file', file);
    return req<ImportResult>(`/cases/import${dry ? '?dry=1' : ''}`, { method: 'POST', body: fd });
  },
  uploadFiles: (files: { file: File; category: string }[]) => {
    const fd = new FormData();
    files.forEach(({ file, category }) => {
      fd.append('files', file);
      fd.append('categories', category);
    });
    return req<FilesUploadResult>('/files/upload', { method: 'POST', body: fd });
  },
  listFiles: () => req<{ items: UploadedFile[]; categories: string[] }>('/files/list'),
  deleteFile: (name: string) =>
    req<{ ok: boolean }>(`/files/${encodeURIComponent(name)}`, { method: 'DELETE' }),
  folderTemplateUrl: '/files/folder-template',
  templateUrl: '/cases/template',
  startRun: (caseIds: number[]) =>
    req<{ ok: boolean; run_id: string; case_nos: string[] }>('/filing/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ case_ids: caseIds }),
    }),
  runs: () => req<{ items: RunMeta[] }>('/filing/runs'),
  run: (id: string) => req<RunMeta>(`/filing/runs/${id}`),
  runLog: (id: string, offset: number) =>
    req<{ offset: number; text: string; status: string }>(`/filing/runs/${id}/log?offset=${offset}`),
  cancelRun: (id: string) => req<{ ok: boolean }>(`/filing/runs/${id}/cancel`, { method: 'POST' }),
  // 平台「我的立案」状态同步
  refreshPlatformStatus: () =>
    req<{ ok: boolean }>('/cases/refresh-platform-status', { method: 'POST' }),
  platformStatus: () =>
    req<{
      running: boolean;
      last: {
        finished_at: string;
        court_account?: string;
        platform_total?: number;
        matched?: number;
        status_changed?: number;
        matched_case_nos?: string[];
        preserve_total?: number;
        preserve_matched?: number;
        preserve_matched_case_nos?: string[];
        fetched_at?: string;
        error?: string;
        items?: PlatformFilingItem[];
        preserve_items?: PlatformPreserveItem[];
      } | null;
    }>('/cases/platform-status'),
  // 认证与账号
  login: (username: string, password: string) =>
    req<{ ok: boolean; token: string; admin: AdminInfo }>('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    }),
  logout: () => req<{ ok: boolean }>('/auth/logout', { method: 'POST' }),
  me: () => req<AdminInfo>('/auth/me'),
  // 管理员账号管理（仅超管）
  adminUsers: () => req<{ items: AdminUser[] }>('/admin/users'),
  adminCreate: (username: string, password: string, display_name: string) =>
    req<{ ok: boolean }>('/admin/users', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password, display_name }),
    }),
  adminToggle: (id: number) => req<{ ok: boolean }>(`/admin/users/${id}/toggle`, { method: 'PUT' }),
  adminResetPassword: (id: number, password: string) =>
    req<{ ok: boolean }>(`/admin/users/${id}/password`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password }),
    }),
  changePassword: (old_password: string, new_password: string) =>
    req<{ ok: boolean }>('/auth/password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ old_password, new_password }),
    }),
  courtAccounts: () => req<{ items: CourtAccount[]; my_bound_id: number | null }>('/court-accounts'),
  createCourtAccount: (data: { username: string; password: string; user_type: string; is_active: boolean }) =>
    req<{ ok: boolean; id: number }>('/court-accounts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  updateCourtAccount: (id: number, data: { password?: string; user_type?: string; is_active?: boolean }) =>
    req<{ ok: boolean }>(`/court-accounts/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  bindCourtAccount: (id: number) =>
    req<{ ok: boolean; bound_court_user_id: number }>(`/court-accounts/${id}/bind`, { method: 'POST' }),
  unbindCourtAccount: () => req<{ ok: boolean }>('/court-accounts/unbind', { method: 'POST' }),
  // 保全案件
  preserveCases: (params: { status?: number; q?: string; page?: number; size?: number }) => {
    const sp = new URLSearchParams();
    if (params.status !== undefined && params.status !== null) sp.set('status', String(params.status));
    if (params.q) sp.set('q', params.q);
    sp.set('page', String(params.page ?? 1));
    sp.set('size', String(params.size ?? 20));
    return req<{ total: number; page: number; size: number; items: PreserveCaseRow[] }>(`/preserve/cases?${sp}`);
  },
  preserveCaseDetail: (id: number) => req<PreserveCaseDetail>(`/preserve/cases/${id}`),
  updatePreserveStatus: (id: number, status: number) =>
    req<{ ok: boolean }>(`/preserve/cases/${id}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status }),
    }),
  startPreserveRun: (caseIds: number[]) =>
    req<{ ok: boolean; run_id: string; case_nos: string[] }>('/preserve/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ case_ids: caseIds }),
    }),
  importPreserveCases: (file: File, dry = false) => {
    const fd = new FormData();
    fd.append('file', file);
    return req<PreserveImportResult>(`/preserve/import${dry ? '?dry=1' : ''}`, { method: 'POST', body: fd });
  },
  preserveTemplateUrl: '/preserve/template',
  // 保全案件材料
  preserveFileCategories: (id: number) => req<{ categories: string[] }>(`/preserve/cases/${id}/file-categories`),
  uploadPreserveFiles: (caseId: number, category: string, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    fd.append('category', category);
    return req<{ ok: boolean; saved: { name: string }[]; rejected: { name: string; reason: string }[] }>(
      `/preserve/cases/${caseId}/files`, { method: 'POST', body: fd });
  },
  deletePreserveFile: (fileId: number) =>
    req<{ ok: boolean }>(`/preserve/files/${fileId}`, { method: 'DELETE' }),
  batchPreserveFiles: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return req<{ ok: boolean; results: { case_no: string; count: number }[]; skipped: string[]; total: number }>(
      '/preserve/files/batch', { method: 'POST', body: fd });
  },
  // 合权系统备份同步
  syncUpload: (file: File, onProgress?: (pct: number) => void) =>
    new Promise<{ ok: boolean; file: string; size: number; message: string }>((resolve, reject) => {
      const fd = new FormData();
      fd.append('file', file);
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${API_BASE}/sync/upload`);
      const token = localStorage.getItem('admin_token') || '';
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100));
      };
      xhr.onload = () => {
        try {
          const body = JSON.parse(xhr.responseText);
          if (xhr.status >= 200 && xhr.status < 300) resolve(body);
          else reject(new Error(body.detail || `HTTP ${xhr.status}`));
        } catch { reject(new Error(`HTTP ${xhr.status}`)); }
      };
      xhr.onerror = () => reject(new Error('网络错误，上传失败'));
      xhr.send(fd);
    }),
  syncStatus: () => req<SyncStatus>('/sync/status'),
  syncRuns: () => req<{ items: SyncRun[] }>('/sync/runs'),
  syncPushLogs: () => req<{ items: SyncPushLog[] }>('/sync/push/logs'),
  syncMonitor: () => req<SyncMonitor>('/sync/monitor'),
  syncFiles: (status?: number, caseNo?: string) => {
    const q = new URLSearchParams();
    if (status !== undefined) q.set('status', String(status));
    if (caseNo) q.set('case_no', caseNo);
    const qs = q.toString();
    return req<SyncFilesResult>(`/sync/files${qs ? `?${qs}` : ''}`);
  },
};

export interface SyncStatus {
  running: boolean;
  current_file: string | null;
  started_at: string | null;
  finished_at: string | null;
  last_result: 'ok' | 'fail' | null;
  log: string;
}

export interface SyncRun {
  id: number;
  source: string;
  started_at: string | null;
  finished_at: string | null;
  cases_new: number;
  cases_updated: number;
  files_new: number;
  status: string;
  message: string | null;
}

export interface SyncPushLog {
  id: number;
  source: string;
  received_at: string | null;
  cases_in: number;
  cases_inserted: number;
  cases_updated: number;
  materials_in: number;
  materials_new: number;
  status: string;
  message: string | null;
}

export interface SyncHeartbeat {
  id: number;
  source: string;
  host: string;
  db_server: string;
  db_name: string;
  mode: string;
  status: string;
  cases_found: number;
  files_uploaded: number;
  message: string | null;
  created_at: string | null;
}

export interface SyncMonitor {
  configured: boolean;
  health: 'ok' | 'error' | 'timeout' | 'unknown';
  last: SyncHeartbeat | null;
  minutes_since: number | null;
  total_24h: number;
  fails_24h: number;
  last_fail: { message: string | null; created_at: string | null } | null;
  timeout_min: number;
}

export interface SyncFileItem {
  id: number;
  case_no: string;
  title: string;
  file_name: string;
  file_category: string;
  upload_status: number;
  file_path: string;
  created_at: string | null;
}

export interface SyncFilesResult {
  items: SyncFileItem[];
  total: number;
  uploaded: number;
  pending: number;
}
