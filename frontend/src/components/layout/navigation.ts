import {
  Activity,
  AlertOctagon,
  Code2,
  FileArchive,
  FileSearch,
  FolderKanban,
  GitBranch,
  GitCompare,
  Layers,
  LayoutDashboard,
  Scale,
  Settings,
  ShieldCheck,
  TerminalSquare,
  UserCircle2,
  Wrench,
  type LucideIcon,
} from "lucide-react";

export type NavSection = "WORKSPACE" | "INTELLIGENCE" | "VERIFICATION" | "GOVERNANCE" | "SYSTEM";

export interface NavItem {
  to: string;
  label: string;
  section: NavSection;
  icon: LucideIcon;
  description?: string;
}

export const NAV_SECTIONS: NavSection[] = [
  "WORKSPACE",
  "INTELLIGENCE",
  "VERIFICATION",
  "GOVERNANCE",
  "SYSTEM",
];

export const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Overview", section: "WORKSPACE", icon: LayoutDashboard, description: "Platform Command Center" },
  { to: "/projects", label: "Projects", section: "WORKSPACE", icon: FolderKanban, description: "Modernization workspaces" },
  { to: "/studio", label: "Migration Studio", section: "WORKSPACE", icon: TerminalSquare, description: "3-pane COBOL-to-Java IDE" },

  { to: "/analysis", label: "Source Analysis", section: "INTELLIGENCE", icon: FileSearch, description: "AST, IR, data items & unsupported constructs" },
  { to: "/rules", label: "Business Rules", section: "INTELLIGENCE", icon: Scale, description: "Extracted domain logic & spans" },
  { to: "/dependencies", label: "Dependencies", section: "INTELLIGENCE", icon: Layers, description: "Copybooks, DB2/SQL, VSAM, File, CICS adapters" },

  { to: "/verification", label: "Verification Lab", section: "VERIFICATION", icon: GitCompare, description: "Sandboxed COBOL vs Java 21 execution" },
  { to: "/failures", label: "Failure Analysis", section: "VERIFICATION", icon: AlertOctagon, description: "RCA hypotheses & verification evidence" },
  { to: "/repairs", label: "Repair Center", section: "VERIFICATION", icon: Wrench, description: "Human-gated patch approvals & regressions" },
  { to: "/migration", label: "Migration Versions", section: "VERIFICATION", icon: Code2, description: "Java 21 code review & immutable versions" },

  { to: "/traceability", label: "Traceability", section: "GOVERNANCE", icon: GitBranch, description: "15-link provenance & gap coverage" },
  { to: "/audit", label: "Audit Ledger", section: "GOVERNANCE", icon: ShieldCheck, description: "SHA-256 hash-chained audit timeline" },
  { to: "/evidence", label: "Evidence & Reports", section: "GOVERNANCE", icon: FileArchive, description: "Export ZIP/JSON/HTML & release readiness" },

  { to: "/settings", label: "Settings", section: "SYSTEM", icon: Settings, description: "System info, theme & runtime telemetry" },
  { to: "/profile", label: "User Profile", section: "SYSTEM", icon: UserCircle2, description: "Identity, RBAC roles & account management" },
];

export const ROUTE_TITLES: Record<string, string> = {
  "/": "Overview",
  "/projects": "Projects",
  "/studio": "Migration Studio",
  "/analysis": "Source Analysis",
  "/rules": "Business Rules",
  "/dependencies": "Dependency Center",
  "/verification": "Verification Lab",
  "/failures": "Failure Analysis",
  "/repairs": "Repair Center",
  "/migration": "Migration Versions",
  "/traceability": "Traceability Center",
  "/audit": "Audit Ledger",
  "/evidence": "Evidence & Reports",
  "/deployment": "Evidence & Reports",
  "/settings": "Settings",
  "/profile": "User Profile",
};

export const BRAND_ICON = Activity;
