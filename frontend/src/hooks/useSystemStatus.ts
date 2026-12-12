import { useQuery } from "@tanstack/react-query";
import { fetchHealth, fetchSystemInfo } from "../services/systemService";

export function useHealthQuery() {
  return useQuery({
    queryKey: ["system", "health"],
    queryFn: fetchHealth,
    retry: 1,
    refetchInterval: 30_000,
  });
}

export function useSystemInfoQuery() {
  return useQuery({
    queryKey: ["system", "info"],
    queryFn: fetchSystemInfo,
    retry: 1,
  });
}
