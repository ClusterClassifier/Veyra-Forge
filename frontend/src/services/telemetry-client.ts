import { useMonitoringStore } from "@/stores/monitoringStore";
import { useSimulationStore } from "@/stores/simulationStore";
import { useUIStore } from "@/stores/uiStore";
import type { FullSystemStateResponse } from "@/types";

export function ingestSnapshotTelemetry(state: FullSystemStateResponse): boolean {
  const simStore = useSimulationStore.getState();
  const tick = state.meta.snapshot_tick;
  const runId = state.simulation.run_id;

  if (!simStore.shouldApplySnapshot(tick, runId)) {
    return false;
  }
  simStore.markSnapshotApplied(tick, runId);

  const simTimeMs = state.meta.snapshot_sim_time_ms;
  const points: Array<{ key: string; point: { tick: number; simTimeMs: number; value: number } }> = [];

  const sup = state.electrical.supply;
  points.push({ key: `${sup.id}:active_power_w`, point: { tick, simTimeMs, value: sup.total_active_power_w } });
  for (const [phase, v] of Object.entries(sup.phase_voltages_v)) {
    points.push({ key: `${sup.id}:voltage_${phase}`, point: { tick, simTimeMs, value: v } });
  }
  for (const [phase, i] of Object.entries(sup.phase_currents_a)) {
    points.push({ key: `${sup.id}:current_${phase}`, point: { tick, simTimeMs, value: i } });
  }

  for (const room of state.infrastructure.rooms) {
    points.push({ key: `${room.id}:temperature_c`, point: { tick, simTimeMs, value: room.temperature_c } });
    if (room.humidity_pct !== null && room.humidity_pct !== undefined) {
      points.push({ key: `${room.id}:humidity_pct`, point: { tick, simTimeMs, value: room.humidity_pct } });
    }
  }

  for (const circuit of state.infrastructure.circuits) {
    points.push({ key: `${circuit.id}:active_power_w`, point: { tick, simTimeMs, value: circuit.active_power_w } });
  }

  useMonitoringStore.getState().recordPoints(runId, points, useUIStore.getState().maxTelemetryPoints);
  return true;
}
