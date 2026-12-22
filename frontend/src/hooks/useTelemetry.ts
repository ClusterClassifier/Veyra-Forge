import { useMonitoringStore } from "@/stores/monitoringStore";

export function useTelemetrySeries(key: string) {
  return useMonitoringStore((s) => s.series[key] ?? []);
}
