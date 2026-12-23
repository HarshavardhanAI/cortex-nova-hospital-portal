import type { TokenResponse } from '../types/clinical';

const API_BASE = '/api/v1';

let accessToken: string | null = null;
let refreshPromise: Promise<TokenResponse | null> | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function getCsrfTokenFromCookie(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : '';
}

export async function refreshSessionToken(): Promise<TokenResponse | null> {
  if (refreshPromise) {
    return refreshPromise;
  }
  refreshPromise = (async () => {
    try {
      const resp = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          'X-CSRF-Token': getCsrfTokenFromCookie(),
        },
      });
      if (!resp.ok) {
        setAccessToken(null);
        return null;
      }
      const data = (await resp.json()) as TokenResponse;
      setAccessToken(data.access_token);
      return data;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true,
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const method = (options.method || 'GET').toUpperCase();
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    const csrf = getCsrfTokenFromCookie();
    if (csrf) {
      headers.set('X-CSRF-Token', csrf);
    }
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  });

  if (resp.status === 401 && retryOn401 && !path.startsWith('/auth/login')) {
    const refreshed = await refreshSessionToken();
    if (refreshed) {
      return apiFetch<T>(path, options, false);
    }
  }

  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const errBody = await resp.json();
      if (typeof errBody.detail === 'string') {
        detail = errBody.detail;
      }
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }

  return (await resp.json()) as T;
}

export async function downloadRecordPdfBlob(recordId: string, inline = false): Promise<Blob> {
  const headers = new Headers();
  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`);
  }
  const url = `${API_BASE}/records/${recordId}/pdf${inline ? '?inline=true' : ''}`;
  let resp = await fetch(url, {
    headers,
    credentials: 'include',
  });
  if (resp.status === 401) {
    const refreshed = await refreshSessionToken();
    if (refreshed) {
      headers.set('Authorization', `Bearer ${refreshed.access_token}`);
      resp = await fetch(url, {
        headers,
        credentials: 'include',
      });
    }
  }
  if (!resp.ok) {
    throw new Error(`Unable to generate PDF (${resp.status})`);
  }
  return resp.blob();
}
