import { useMutation, useQueryClient } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { apiClient } from "@/services/http";
import { useSimulationStore } from "@/stores/simulationStore";
import type { CommandExecutionResponse } from "@/types";

export function useSimulationControls() {
  const qc = useQueryClient();
  const pushToast = useSimulationStore((s) => s.pushToast);

  const onSettled = (res?: CommandExecutionResponse) => {
    void qc.invalidateQueries({ queryKey: QUERY_KEYS.state });
    if (res && !res.ok) {
      pushToast({
        tone: "error",
        title: `Command Rejected (${res.command_key})`,
        message: res.message || "Backend rejected command",
      });
    }
  };

  const onError = (err: unknown) => {
    pushToast({
      tone: "error",
      title: "Request Failed",
      message: err instanceof Error ? err.message : "Network error",
    });
  };

  return {
    start: useMutation({ mutationFn: () => apiClient.startSim(), onSuccess: onSettled, onError }),
    pause: useMutation({ mutationFn: () => apiClient.pauseSim(), onSuccess: onSettled, onError }),
    resume: useMutation({ mutationFn: () => apiClient.resumeSim(), onSuccess: onSettled, onError }),
    stop: useMutation({ mutationFn: () => apiClient.stopSim(), onSuccess: onSettled, onError }),
    step: useMutation({ mutationFn: (count: number) => apiClient.stepSim(count), onSuccess: onSettled, onError }),
    setSpeed: useMutation({ mutationFn: (mult: number) => apiClient.setSpeed(mult), onSuccess: onSettled, onError }),
    setTickDuration: useMutation({
      mutationFn: (ms: number) => apiClient.setTickDuration(ms),
      onSuccess: onSettled,
      onError,
    }),
    runCommand: useMutation({
      mutationFn: ({ command, args }: { command: string; args?: Record<string, unknown> }) =>
        apiClient.submitCommand(command, args || {}),
      onSuccess: onSettled,
      onError,
    }),
  };
}
