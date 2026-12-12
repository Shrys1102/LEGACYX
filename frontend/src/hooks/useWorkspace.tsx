import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

type ThemeMode = "dark" | "light";

interface WorkspaceContextValue {
  activeProjectId: string;
  setActiveProjectId: (id: string) => void;
  theme: ThemeMode;
  toggleTheme: () => void;
  sidebarCollapsed: boolean;
  toggleSidebarCollapsed: () => void;
  commandOpen: boolean;
  setCommandOpen: (open: boolean) => void;
}

const DEFAULT_VALUE: WorkspaceContextValue = {
  activeProjectId: "",
  setActiveProjectId: () => undefined,
  theme: "dark",
  toggleTheme: () => undefined,
  sidebarCollapsed: false,
  toggleSidebarCollapsed: () => undefined,
  commandOpen: false,
  setCommandOpen: () => undefined,
};

const WorkspaceContext = createContext<WorkspaceContextValue>(DEFAULT_VALUE);

const THEME_STORAGE_KEY = "legacyx_theme_mode";
const ACTIVE_PROJECT_KEY = "legacyx_active_project_id";

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [activeProjectId, setActiveProjectIdState] = useState<string>(() => {
    try {
      return window.sessionStorage.getItem(ACTIVE_PROJECT_KEY) ?? "";
    } catch {
      return "";
    }
  });
  const [theme, setTheme] = useState<ThemeMode>(() => {
    try {
      const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
      return saved === "light" ? "light" : "dark";
    } catch {
      return "dark";
    }
  });
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "light") {
      root.classList.add("theme-light");
      root.classList.remove("dark");
    } else {
      root.classList.remove("theme-light");
      root.classList.add("dark");
    }
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage access restrictions
    }
  }, [theme]);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  const setActiveProjectId = useCallback((id: string) => {
    setActiveProjectIdState(id);
    try {
      if (id) window.sessionStorage.setItem(ACTIVE_PROJECT_KEY, id);
      else window.sessionStorage.removeItem(ACTIVE_PROJECT_KEY);
    } catch {
      // Ignore storage access errors
    }
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  const toggleSidebarCollapsed = useCallback(() => {
    setSidebarCollapsed((prev) => !prev);
  }, []);

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      activeProjectId,
      setActiveProjectId,
      theme,
      toggleTheme,
      sidebarCollapsed,
      toggleSidebarCollapsed,
      commandOpen,
      setCommandOpen,
    }),
    [activeProjectId, setActiveProjectId, theme, toggleTheme, sidebarCollapsed, toggleSidebarCollapsed, commandOpen],
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  return useContext(WorkspaceContext);
}
