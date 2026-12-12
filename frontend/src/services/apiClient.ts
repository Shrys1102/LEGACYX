import type { ProblemDetail } from "../types/system";

const rawBaseUrl = import.meta.env.VITE_API_BASE_URL as string | undefined;
// Empty string ("") enables same-origin relative /api/v1 requests behind Nginx in production.
export const API_BASE_URL =
  rawBaseUrl === undefined
    ? "http://localhost:8000"
    : rawBaseUrl.trim().replace(/\/+$/, "");

const ACCESS_TOKEN_KEY = "legacyx_access_token";
const REFRESH_TOKEN_KEY = "legacyx_refresh_token";
const USER_PROFILE_KEY = "legacyx_user_profile";

let memoryAccessToken: string | null = null;
let memoryRefreshToken: string | null = null;
let refreshInFlight: Promise<boolean> | null = null;

function readStorage(key: string): string | null {
  try {
    if (typeof window !== "undefined" && window.sessionStorage) {
      return window.sessionStorage.getItem(key);
    }
  } catch {
    // Ignore storage access errors in restricted frames/tests
  }
  return null;
}

function writeStorage(key: string, value: string | null): void {
  try {
    if (typeof window !== "undefined" && window.sessionStorage) {
      if (value === null) {
        window.sessionStorage.removeItem(key);
      } else {
        window.sessionStorage.setItem(key, value);
      }
    }
  } catch {
    // Ignore storage errors
  }
}

export function getAuthToken(): string | null {
  return readStorage(ACCESS_TOKEN_KEY) ?? memoryAccessToken;
}

export function getRefreshToken(): string | null {
  return readStorage(REFRESH_TOKEN_KEY) ?? memoryRefreshToken;
}

export function setAuthTokens(accessToken: string | null, refreshToken: string | null): void {
  memoryAccessToken = accessToken;
  memoryRefreshToken = refreshToken;
  writeStorage(ACCESS_TOKEN_KEY, accessToken);
  writeStorage(REFRESH_TOKEN_KEY, refreshToken);
}

export function getStoredUserJson(): string | null {
  return readStorage(USER_PROFILE_KEY);
}

export function setStoredUserJson(profileJson: string | null): void {
  writeStorage(USER_PROFILE_KEY, profileJson);
}

export function clearAuthSession(): void {
  setAuthTokens(null, null);
  setStoredUserJson(null);
}

function buildAuthHeaders(extra: Record<string, string>): Record<string, string> {
  const token = getAuthToken();
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra;
}

export class ApiRequestError extends Error {
  readonly status: number;
  readonly problem?: ProblemDetail;

  constructor(message: string, status: number, problem?: ProblemDetail) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.problem = problem;
  }
}

async function attemptTokenRefresh(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;

  const refreshToken = getRefreshToken();
  if (!refreshToken) return false;

  refreshInFlight = (async () => {
    try {
      const resp = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!resp.ok) {
        clearAuthSession();
        return false;
      }
      const data = (await resp.json()) as {
        access_token: string;
        refresh_token: string;
        user?: unknown;
      };
      setAuthTokens(data.access_token, data.refresh_token);
      if (data.user) {
        setStoredUserJson(JSON.stringify(data.user));
      }
      return true;
    } catch {
      clearAuthSession();
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

function shouldAttemptRefresh(path: string, status: number): boolean {
  if (status !== 401) return false;
  if (path.includes("/auth/login") || path.includes("/auth/refresh")) return false;
  return Boolean(getRefreshToken());
}

async function fetchWithAutoRefresh(
  path: string,
  buildInit: () => RequestInit,
): Promise<Response> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;
  try {
    response = await fetch(url, buildInit());
  } catch (err) {
    const message = err instanceof Error ? err.message : "Network request failed";
    throw new ApiRequestError(`Unable to reach backend at ${API_BASE_URL}: ${message}`, 0);
  }

  if (shouldAttemptRefresh(path, response.status)) {
    const refreshed = await attemptTokenRefresh();
    if (refreshed) {
      try {
        response = await fetch(url, buildInit());
      } catch (err) {
        const message = err instanceof Error ? err.message : "Network request failed";
        throw new ApiRequestError(`Unable to reach backend at ${API_BASE_URL}: ${message}`, 0);
      }
    }
  }
  return response;
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let problem: ProblemDetail | undefined;
    try {
      problem = (await response.json()) as ProblemDetail;
    } catch {
      // Non-JSON error body
    }
    throw new ApiRequestError(
      problem?.detail || `Request failed with HTTP ${response.status}`,
      response.status,
      problem,
    );
  }
  return (await response.json()) as T;
}

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetchWithAutoRefresh(path, () => ({
    method: "GET",
    headers: buildAuthHeaders({ Accept: "application/json" }),
  }));
  return handleResponse<T>(response);
}

export async function apiPostJson<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetchWithAutoRefresh(path, () => ({
    method: "POST",
    headers: buildAuthHeaders({
      Accept: "application/json",
      "Content-Type": "application/json",
    }),
    body: body !== undefined ? JSON.stringify(body) : undefined,
  }));
  return handleResponse<T>(response);
}

export async function apiPatchJson<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetchWithAutoRefresh(path, () => ({
    method: "PATCH",
    headers: buildAuthHeaders({
      Accept: "application/json",
      "Content-Type": "application/json",
    }),
    body: body !== undefined ? JSON.stringify(body) : undefined,
  }));
  return handleResponse<T>(response);
}

export async function apiUploadFiles<T>(path: string, formData: FormData): Promise<T> {
  const response = await fetchWithAutoRefresh(path, () => ({
    method: "POST",
    headers: buildAuthHeaders({ Accept: "application/json" }),
    body: formData,
  }));
  return handleResponse<T>(response);
}

export async function apiDownloadBlob(path: string): Promise<{ blob: Blob; filename: string | null }> {
  const response = await fetchWithAutoRefresh(path, () => ({
    method: "GET",
    headers: buildAuthHeaders({}),
  }));
  if (!response.ok) {
    let problem: ProblemDetail | undefined;
    try {
      problem = (await response.json()) as ProblemDetail;
    } catch {
      // Non-JSON error body
    }
    throw new ApiRequestError(
      problem?.detail || `Download failed with HTTP ${response.status}`,
      response.status,
      problem,
    );
  }
  const disposition = response.headers.get("Content-Disposition");
  const match = disposition ? /filename="?([^";\n]+)"?/i.exec(disposition) : null;
  const blob = await response.blob();
  return { blob, filename: match?.[1] ?? null };
}
