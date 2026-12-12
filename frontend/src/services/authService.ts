import {
  apiGet,
  apiPatchJson,
  apiPostJson,
  clearAuthSession,
  getRefreshToken,
  getStoredUserJson,
  setAuthTokens,
  setStoredUserJson,
} from "./apiClient";
import type { AuthMeResponse, RoleName, TokenResponse, UserSummary } from "../types/auth";

export async function loginWithPassword(email: string, password: string): Promise<TokenResponse> {
  const res = await apiPostJson<TokenResponse>("/api/v1/auth/login", { email, password });
  setAuthTokens(res.access_token, res.refresh_token);
  setStoredUserJson(JSON.stringify(res.user));
  return res;
}

export async function devBootstrapAdmin(
  email: string,
  full_name: string,
  password: string,
): Promise<TokenResponse> {
  const res = await apiPostJson<TokenResponse>("/api/v1/auth/dev-bootstrap", {
    email,
    full_name,
    password,
  });
  setAuthTokens(res.access_token, res.refresh_token);
  setStoredUserJson(JSON.stringify(res.user));
  return res;
}

export async function logoutSession(): Promise<void> {
  const refresh = getRefreshToken();
  try {
    await apiPostJson<{ status: string }>("/api/v1/auth/logout", {
      refresh_token: refresh,
    });
  } finally {
    clearAuthSession();
  }
}

export function fetchAuthMe(): Promise<AuthMeResponse> {
  return apiGet<AuthMeResponse>("/api/v1/auth/me");
}

export function listUsers(): Promise<UserSummary[]> {
  return apiGet<UserSummary[]>("/api/v1/auth/users");
}

export function createUser(payload: {
  email: string;
  full_name: string;
  password: string;
  role: RoleName;
}): Promise<UserSummary> {
  return apiPostJson<UserSummary>("/api/v1/auth/users", payload);
}

export function updateUserRole(
  userId: string,
  payload: { role: RoleName; is_active: boolean },
): Promise<UserSummary> {
  return apiPatchJson<UserSummary>(`/api/v1/auth/users/${userId}/role`, payload);
}

export function getCachedUser(): UserSummary | null {
  const raw = getStoredUserJson();
  if (!raw) return null;
  try {
    return JSON.parse(raw) as UserSummary;
  } catch {
    return null;
  }
}
