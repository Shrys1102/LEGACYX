import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Lock, LogOut, ShieldCheck, UserCheck, UserPlus, Users } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { ApiRequestError } from "../../services/apiClient";
import {
  createUser,
  devBootstrapAdmin,
  fetchAuthMe,
  listUsers,
  loginWithPassword,
  logoutSession,
  updateUserRole,
} from "../../services/authService";
import type { RoleName } from "../../types/auth";
import { formatUtcTimestamp } from "../../utils/format";

const ROLE_CAPABILITIES: Array<{ role: RoleName; summary: string }> = [
  { role: "ADMIN", summary: "Full platform governance, user/role management, verification, repair approval (non-self), and audit verify." },
  { role: "ENGINEER", summary: "Create own projects, upload COBOL sources, run analysis/rules/migrations, verify, propose & apply repairs." },
  { role: "REVIEWER", summary: "Read projects/verifications, independently approve/reject business rules, migrations & repairs, export evidence." },
  { role: "AUDITOR", summary: "Strict read-only governance across projects, audit ledger, hash-chain verification, traceability, and evidence exports." },
];

export function ProfilePage() {
  const queryClient = useQueryClient();
  const { notify } = useNotifications();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [bootName, setBootName] = useState("");
  const [showBootstrap, setShowBootstrap] = useState(false);

  const [newUserEmail, setNewUserEmail] = useState("");
  const [newUserName, setNewUserName] = useState("");
  const [newUserPw, setNewUserPw] = useState("");
  const [newUserRole, setNewUserRole] = useState<RoleName>("ENGINEER");

  const authMeQuery = useQuery({
    queryKey: ["auth", "me"],
    queryFn: fetchAuthMe,
    retry: false,
  });

  const isAdmin = authMeQuery.data?.role === "ADMIN";
  const usersQuery = useQuery({
    queryKey: ["auth", "users"],
    queryFn: listUsers,
    enabled: Boolean(isAdmin),
    retry: false,
  });

  const loginMut = useMutation({
    mutationFn: () => loginWithPassword(email.trim(), password),
    onSuccess: async (res) => {
      setPassword("");
      await queryClient.invalidateQueries();
      notify({
        title: "Signed in",
        message: `Authenticated as ${res.user.email} (${res.user.role}).`,
        tone: "success",
      });
    },
    onError: (err) => {
      notify({
        title: "Sign-in failed",
        message: err instanceof ApiRequestError ? err.message : "Invalid credentials.",
        tone: "error",
      });
    },
  });

  const bootstrapMut = useMutation({
    mutationFn: () => devBootstrapAdmin(email.trim(), bootName.trim() || "Security Admin", password),
    onSuccess: async (res) => {
      setPassword("");
      setShowBootstrap(false);
      await queryClient.invalidateQueries();
      notify({
        title: "Initial ADMIN bootstrapped",
        message: `${res.user.email} created and signed in.`,
        tone: "success",
      });
    },
    onError: (err) => {
      notify({
        title: "Bootstrap blocked",
        message: err instanceof ApiRequestError ? err.message : "Bootstrap unavailable.",
        tone: "error",
      });
    },
  });

  const logoutMut = useMutation({
    mutationFn: logoutSession,
    onSuccess: async () => {
      await queryClient.invalidateQueries();
      notify({ title: "Signed out", message: "Active access and refresh tokens revoked.", tone: "info" });
    },
  });

  const createUserMut = useMutation({
    mutationFn: () =>
      createUser({
        email: newUserEmail.trim(),
        full_name: newUserName.trim(),
        password: newUserPw,
        role: newUserRole,
      }),
    onSuccess: async (user) => {
      setNewUserEmail("");
      setNewUserName("");
      setNewUserPw("");
      await queryClient.invalidateQueries({ queryKey: ["auth", "users"] });
      notify({ title: "User created", message: `${user.email} (${user.role})`, tone: "success" });
    },
    onError: (err) => {
      notify({
        title: "Failed to create user",
        message: err instanceof ApiRequestError ? err.message : "Error",
        tone: "error",
      });
    },
  });

  const roleMut = useMutation({
    mutationFn: ({ id, role, isActive }: { id: string; role: RoleName; isActive: boolean }) =>
      updateUserRole(id, { role, is_active: isActive }),
    onSuccess: async (u) => {
      await queryClient.invalidateQueries({ queryKey: ["auth", "users"] });
      notify({ title: `Updated ${u.email}`, message: `Role=${u.role}, active=${u.is_active}`, tone: "info" });
    },
  });

  const handleLogin = (e: FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) return;
    if (showBootstrap) bootstrapMut.mutate();
    else loginMut.mutate();
  };

  const me = authMeQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-border pb-4">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
            Session Authentication &amp; Separation of Duties
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.025em] text-ink-primary">
            User Profile &amp; RBAC Identity
          </h1>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Cryptographic session identity, permission grants, and administrator role management.
          </p>
        </div>

        {me && (
          <div className="flex items-center gap-2">
            <StatusBadge
              label={
                me.authenticated
                  ? `${me.role}: ${me.email}`
                  : me.auth_enforced
                    ? "UNAUTHENTICATED"
                    : "ANON FALLBACK (TEST/DEV)"
              }
              variant={me.authenticated ? "success" : me.auth_enforced ? "danger" : "warning"}
              dot
            />
            {me.authenticated && (
              <button
                type="button"
                onClick={() => logoutMut.mutate()}
                disabled={logoutMut.isPending}
                className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
              >
                <LogOut className="h-3.5 w-3.5" /> Sign Out
              </button>
            )}
          </div>
        )}
      </div>

      {authMeQuery.isError && (
        <ErrorBanner
          title="Unable to verify identity"
          message={authMeQuery.error instanceof Error ? authMeQuery.error.message : "Auth probe failed."}
          onRetry={() => void authMeQuery.refetch()}
        />
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel
          title="Authentication Session"
          description="Authenticate with scrypt-verified credentials to obtain short-lived HS256 JWT + rotated refresh token"
          actions={
            <button
              type="button"
              onClick={() => setShowBootstrap((v) => !v)}
              className="text-xs font-medium text-accent hover:underline"
            >
              {showBootstrap ? "Standard Sign-In" : "Dev Initial Admin Bootstrap"}
            </button>
          }
        >
          <form onSubmit={handleLogin} className="space-y-3 text-xs">
            <div>
              <label htmlFor="profile-email" className="mb-1 block text-ink-secondary">
                Email Address
              </label>
              <input
                id="profile-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="engineer@legacyx.local"
                className="w-full rounded border border-border bg-canvas px-3 py-1.5 text-ink-primary"
              />
            </div>

            {showBootstrap && (
              <div>
                <label htmlFor="profile-fullname" className="mb-1 block text-ink-secondary">
                  Full Name (Dev Bootstrap)
                </label>
                <input
                  id="profile-fullname"
                  type="text"
                  value={bootName}
                  onChange={(e) => setBootName(e.target.value)}
                  placeholder="Initial Platform Admin"
                  className="w-full rounded border border-border bg-canvas px-3 py-1.5 text-ink-primary"
                />
              </div>
            )}

            <div>
              <label htmlFor="profile-password" className="mb-1 block text-ink-secondary">
                Password
              </label>
              <input
                id="profile-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 8 characters"
                className="w-full rounded border border-border bg-canvas px-3 py-1.5 text-ink-primary"
              />
            </div>

            <button
              type="submit"
              disabled={loginMut.isPending || bootstrapMut.isPending}
              className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-md bg-accent px-4 font-semibold text-accent-ink transition hover:opacity-90 disabled:opacity-40"
            >
              {showBootstrap ? <KeyRound className="h-3.5 w-3.5" /> : <Lock className="h-3.5 w-3.5" />}
              <span>
                {showBootstrap ? "Run Dev Admin Bootstrap" : loginMut.isPending ? "Signing In..." : "Sign In"}
              </span>
            </button>
          </form>
        </Panel>

        <Panel
          title="Current Identity & Active Permissions"
          description="Live grants returned by /api/v1/auth/me"
        >
          {authMeQuery.isLoading ? (
            <LoadingState label="Checking active RBAC claims..." />
          ) : me ? (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded border border-border bg-canvas/60 px-3 py-2">
                <span className="flex items-center gap-2 text-ink-secondary">
                  <UserCheck className="h-4 w-4 text-accent" /> Actor
                </span>
                <span className="font-mono text-ink-primary">
                  {me.full_name} ({me.email})
                </span>
              </div>
              <div className="flex items-center justify-between rounded border border-border bg-canvas/60 px-3 py-2">
                <span className="text-ink-secondary">Assigned Role</span>
                <StatusBadge label={me.role} variant="info" />
              </div>
              <div>
                <div className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                  Granted Permissions ({me.permissions.length})
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {me.permissions.map((perm) => (
                    <span
                      key={perm}
                      className="rounded border border-border bg-canvas px-2 py-0.5 font-mono text-[11px] text-ink-secondary"
                    >
                      {perm}
                    </span>
                  ))}
                  {me.permissions.length === 0 && (
                    <span className="text-ink-muted">Sign in to inspect granted permissions.</span>
                  )}
                </div>
              </div>
            </div>
          ) : null}
        </Panel>
      </div>

      <Panel
        title="Enterprise RBAC Role Matrix & Separation of Duties"
        description="Server-enforced boundaries; repair self-approval is blocked on the backend"
      >
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          {ROLE_CAPABILITIES.map((rc) => (
            <div key={rc.role} className="rounded border border-border bg-canvas/50 p-3">
              <div className="flex items-center gap-1.5 font-mono font-semibold text-ink-primary">
                <ShieldCheck className="h-3.5 w-3.5 text-accent" />
                {rc.role}
              </div>
              <p className="mt-1.5 text-[11px] leading-relaxed text-ink-secondary">{rc.summary}</p>
            </div>
          ))}
        </div>
      </Panel>

      {isAdmin && (
        <Panel
          title="Administrator User & Role Provisioning"
          description="Create team accounts and manage role assignments (ADMIN only)"
        >
          <div className="grid gap-6 lg:grid-cols-12 text-xs">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                createUserMut.mutate();
              }}
              className="space-y-3 lg:col-span-4"
            >
              <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                Provision User
              </div>
              <input
                type="email"
                required
                value={newUserEmail}
                onChange={(e) => setNewUserEmail(e.target.value)}
                placeholder="Email"
                className="w-full rounded border border-border bg-canvas px-2.5 py-1.5 text-ink-primary"
              />
              <input
                type="text"
                required
                value={newUserName}
                onChange={(e) => setNewUserName(e.target.value)}
                placeholder="Full Name"
                className="w-full rounded border border-border bg-canvas px-2.5 py-1.5 text-ink-primary"
              />
              <input
                type="password"
                required
                minLength={8}
                value={newUserPw}
                onChange={(e) => setNewUserPw(e.target.value)}
                placeholder="Password (min 8 chars)"
                className="w-full rounded border border-border bg-canvas px-2.5 py-1.5 text-ink-primary"
              />
              <select
                value={newUserRole}
                onChange={(e) => setNewUserRole(e.target.value as RoleName)}
                className="w-full rounded border border-border bg-canvas px-2.5 py-1.5 text-ink-primary"
              >
                <option value="ENGINEER">ENGINEER</option>
                <option value="REVIEWER">REVIEWER</option>
                <option value="AUDITOR">AUDITOR</option>
                <option value="ADMIN">ADMIN</option>
              </select>
              <button
                type="submit"
                disabled={createUserMut.isPending}
                className="inline-flex h-8 w-full items-center justify-center gap-1.5 rounded-md bg-accent px-3 font-semibold text-accent-ink transition hover:opacity-90 disabled:opacity-40"
              >
                <UserPlus className="h-3.5 w-3.5" /> Create Account
              </button>
            </form>

            <div className="lg:col-span-8">
              <div className="mb-2 flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                <Users className="h-3.5 w-3.5" /> Registered Accounts ({(usersQuery.data ?? []).length})
              </div>
              <div className="max-h-72 divide-y divide-border overflow-y-auto rounded border border-border">
                {(usersQuery.data ?? []).map((u) => (
                  <div key={u.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                    <div>
                      <div className="font-medium text-ink-primary">
                        {u.full_name} <span className="font-mono text-ink-muted">({u.email})</span>
                      </div>
                      <div className="font-mono text-[10px] text-ink-muted">
                        Last login: {formatUtcTimestamp(u.last_login_at ?? undefined)}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <select
                        value={u.role}
                        onChange={(e) =>
                          roleMut.mutate({
                            id: u.id,
                            role: e.target.value as RoleName,
                            isActive: u.is_active,
                          })
                        }
                        className="rounded border border-border bg-canvas px-2 py-1 font-mono text-[11px] text-ink-primary"
                      >
                        <option value="ADMIN">ADMIN</option>
                        <option value="ENGINEER">ENGINEER</option>
                        <option value="REVIEWER">REVIEWER</option>
                        <option value="AUDITOR">AUDITOR</option>
                      </select>
                      <button
                        type="button"
                        onClick={() =>
                          roleMut.mutate({
                            id: u.id,
                            role: u.role as RoleName,
                            isActive: !u.is_active,
                          })
                        }
                        className="rounded border border-border bg-surface-elevated px-2 py-1 text-[11px]"
                      >
                        {u.is_active ? "Disable" : "Enable"}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </Panel>
      )}
    </div>
  );
}
