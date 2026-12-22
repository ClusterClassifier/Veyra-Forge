import { create } from "zustand";

interface InfrastructureUIState {
  viewMode: "hierarchy" | "topology";
  selectedEntityId: string | null;
  selectedEntityType: string | null;
  setViewMode: (mode: "hierarchy" | "topology") => void;
  selectEntity: (id: string | null, type?: string | null) => void;
}

export const useInfrastructureStore = create<InfrastructureUIState>((set) => ({
  viewMode: "topology",
  selectedEntityId: null,
  selectedEntityType: null,
  setViewMode: (viewMode) => set({ viewMode }),
  selectEntity: (selectedEntityId, selectedEntityType = null) =>
    set({ selectedEntityId, selectedEntityType }),
}));
