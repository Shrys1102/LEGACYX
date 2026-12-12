import { motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { Toaster } from "../ui/sonner";
import { TooltipProvider } from "../ui/Tooltip";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

export function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { pathname } = useLocation();
  const isIdeStudio = pathname === "/studio";

  return (
    <TooltipProvider delayDuration={180}>
      <a
        href="#main-workspace"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-accent focus:px-3 focus:py-1.5 focus:text-xs focus:font-semibold focus:text-accent-ink"
      >
        Skip to workspace
      </a>
      <div className="flex h-screen w-full overflow-hidden bg-canvas text-ink-primary">
        <Sidebar mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <TopBar onOpenMobileMenu={() => setMobileOpen(true)} />
          <main
            id="main-workspace"
            className={`flex-1 overflow-y-auto ${
              isIdeStudio ? "px-3 py-3 sm:px-4 lg:px-5" : "px-4 py-5 sm:px-6 lg:px-9 lg:py-6"
            }`}
          >
            <motion.div
              key={pathname}
              initial={{ opacity: 0.94, y: 2 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.12, ease: "easeOut" }}
              className={
                isIdeStudio
                  ? "mx-auto flex h-full w-full flex-col gap-3"
                  : "mx-auto max-w-[1400px] space-y-6"
              }
            >
              {children}
            </motion.div>
          </main>
        </div>
        <Toaster />
      </div>
    </TooltipProvider>
  );
}
