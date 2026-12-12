import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { toast } from "sonner";

export type NotificationTone = "info" | "success" | "warning" | "error";

export interface NotificationItem {
  id: string;
  title: string;
  message?: string;
  tone: NotificationTone;
}

interface NotificationContextValue {
  notifications: NotificationItem[];
  notify: (item: Omit<NotificationItem, "id">) => void;
  dismiss: (id: string) => void;
}

const NotificationContext = createContext<NotificationContextValue | null>(null);

export function NotificationProvider({ children }: { children: ReactNode }) {
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setNotifications((prev) => prev.filter((item) => item.id !== id));
    toast.dismiss(id);
  }, []);

  const notify = useCallback(
    (item: Omit<NotificationItem, "id">) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setNotifications((prev) => [...prev.slice(-3), { ...item, id }]);
      const opts = { id, description: item.message, duration: 4500 };
      if (item.tone === "success") toast.success(item.title, opts);
      else if (item.tone === "warning") toast.warning(item.title, opts);
      else if (item.tone === "error") toast.error(item.title, opts);
      else toast.info(item.title, opts);
      window.setTimeout(() => {
        setNotifications((prev) => prev.filter((entry) => entry.id !== id));
      }, 4500);
    },
    [],
  );

  return (
    <NotificationContext.Provider value={{ notifications, notify, dismiss }}>
      {children}
    </NotificationContext.Provider>
  );
}

export function useNotifications(): NotificationContextValue {
  const ctx = useContext(NotificationContext);
  if (!ctx) {
    throw new Error("useNotifications must be used inside NotificationProvider");
  }
  return ctx;
}
