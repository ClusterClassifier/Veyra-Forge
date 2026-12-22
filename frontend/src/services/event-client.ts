import type { QueryClient } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { apiClient } from "@/services/http";
import { ResilientWebSocketClient } from "@/services/websocket";
import { useEventStore } from "@/stores/eventStore";
import { useSimulationStore } from "@/stores/simulationStore";
import { useUIStore } from "@/stores/uiStore";
import type { PublicSimulationEvent } from "@/types";

export class EventClient {
  private wsClient: ResilientWebSocketClient | null = null;
  private queryClient: QueryClient;

  constructor(queryClient: QueryClient) {
    this.queryClient = queryClient;
  }

  start(): void {
    if (this.wsClient) return;
    this.wsClient = new ResilientWebSocketClient(
      () => useUIStore.getState().lanToken,
      {
        onStatusChange: (status) => {
          useSimulationStore.getState().setConnectionStatus(status);
        },
        onMessage: (msg) => {
          const mtype = msg.type;
          if (mtype === "simulation_event") {
            const ev = msg as unknown as PublicSimulationEvent;
            const prevSeq = useEventStore.getState().lastSequenceNumber;
            if (prevSeq > 0 && ev.sequence_number > prevSeq + 1) {
              void this.reconcile(prevSeq);
            }
            useEventStore.getState().appendEvents([ev]);
            if (ev.event_type.includes("trip") || ev.category === "ERROR") {
              useSimulationStore.getState().pushToast({
                tone: "error",
                title: ev.event_type,
                message: `Tick ${ev.tick}${ev.target_id ? ` • ${ev.target_id}` : ""}`,
              });
            }
          } else if (mtype === "warning" && msg.code === "SLOW_CLIENT_DROPPED") {
            void this.reconcile(useEventStore.getState().lastSequenceNumber);
          }
        },
        onReconnected: () => {
          void this.reconcile(useEventStore.getState().lastSequenceNumber);
        },
      }
    );
    this.wsClient.connect();
    void this.reconcile(0);
  }

  async reconcile(afterSequence: number): Promise<void> {
    try {
      await this.queryClient.invalidateQueries({ queryKey: QUERY_KEYS.state });
      const recent = await apiClient.fetchRecentEvents(afterSequence > 0 ? afterSequence : undefined, 200);
      useEventStore.getState().appendEvents(recent.events);
    } catch {
      // Ignore transient reconciliation failure during reconnect
    }
  }

  stop(): void {
    this.wsClient?.disconnect();
    this.wsClient = null;
  }
}
