import { useQuery } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { apiClient } from "@/services/http";
import { useSimulationStore } from "@/stores/simulationStore";
import type { ConnectionStatus } from "@/types";

export function useConnectionStatus() {
  const wsStatus = useSimulationStore((s) => s.connectionStatus);
  const healthQuery = useQuery({
    queryKey: QUERY_KEYS.health,
    queryFn: apiClient.fetchHealth,
    refetchInterval: 5000,
    retry: false,
  });

  let status: ConnectionStatus = wsStatus;
  if (healthQuery.isError) {
    status = "BACKEND_UNAVAILABLE";
  }

  return {
    status,
    health: healthQuery.data,
    isBackendOnline: !healthQuery.isError && Boolean(healthQuery.data),
  };
}
