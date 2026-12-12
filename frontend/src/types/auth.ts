export type RoleName = "ADMIN" | "ENGINEER" | "REVIEWER" | "AUDITOR";

export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
  role: RoleName | string;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  expires_at: string;
  user: UserSummary;
  permissions: string[];
}

export interface AuthMeResponse {
  authenticated: boolean;
  auth_enforced: boolean;
  user_id: string | null;
  email: string;
  full_name: string;
  role: string;
  permissions: string[];
}
