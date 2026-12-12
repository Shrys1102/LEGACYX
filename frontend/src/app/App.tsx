import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { BrowserRouter } from "react-router-dom";
import { TooltipProvider } from "../components/ui/Tooltip";
import { NotificationProvider } from "../hooks/useNotifications";
import { WorkspaceProvider } from "../hooks/useWorkspace";
import { AppRoutes } from "./router";

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        refetchOnWindowFocus: false,
      },
    },
  });
}

const defaultQueryClient = createQueryClient();

export function App() {
  return (
    <QueryClientProvider client={defaultQueryClient}>
      <MotionConfig reducedMotion="user">
        <NotificationProvider>
          <WorkspaceProvider>
            <TooltipProvider delayDuration={300}>
              <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
                <AppRoutes />
              </BrowserRouter>
            </TooltipProvider>
          </WorkspaceProvider>
        </NotificationProvider>
      </MotionConfig>
    </QueryClientProvider>
  );
}
