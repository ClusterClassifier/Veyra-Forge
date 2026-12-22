import { describe, expect, it } from "vitest";
import { useSimulationStore } from "@/stores/simulationStore";
import { archiveFilenameSchema, speedSchema } from "@/utils/validation";

describe("Veyra Forge Frontend Core Guards", () => {
  it("enforces monotonic snapshot_tick guard unless run_id changes", () => {
    const store = useSimulationStore.getState();
    store.markSnapshotApplied(10, "RUN-A");
    expect(store.shouldApplySnapshot(9, "RUN-A")).toBe(false);
    expect(store.shouldApplySnapshot(10, "RUN-A")).toBe(true);
    expect(store.shouldApplySnapshot(11, "RUN-A")).toBe(true);
    expect(store.shouldApplySnapshot(0, "RUN-B")).toBe(true);
  });

  it("validates speed multiplier and archive filenames", () => {
    expect(speedSchema.safeParse({ speed_multiplier: 2.5 }).success).toBe(true);
    expect(speedSchema.safeParse({ speed_multiplier: 0 }).success).toBe(false);
    expect(archiveFilenameSchema.safeParse("snapshot.fhr").success).toBe(true);
    expect(archiveFilenameSchema.safeParse("../evil.fhr").success).toBe(false);
  });
});
