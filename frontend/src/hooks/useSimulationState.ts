import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { apiClient } from "@/services/http";
import { ingestSnapshotTelemetry } from "@/services/telemetry-client";
import { useUIStore } from "@/stores/uiStore";

export function useSimulationState() {
  const pollIntervalMs = useUIStore((s) => s.pollIntervalMs);

  const query = useQuery({
    queryKey: QUERY_KEYS.state,
    queryFn: apiClient.fetchState,
    refetchInterval: pollIntervalMs,
    retry: 1,
  });

  useEffect(() => {
    if (query.data) {
      ingestSnapshotTelemetry(query.data);
    }
  }, [query.data]);

  return query;
}
