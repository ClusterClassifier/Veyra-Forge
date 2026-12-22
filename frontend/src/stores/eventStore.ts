import { create } from "zustand";
import type { PublicSimulationEvent } from "@/types";

const MAX_EVENTS = 1000;

interface EventStoreState {
  events: PublicSimulationEvent[];
  lastSequenceNumber: number;
  categoryFilter: string;
  searchQuery: string;
  autoScroll: boolean;
  unreadAlerts: number;
  appendEvents: (incoming: PublicSimulationEvent[]) => void;
  setCategoryFilter: (cat: string) => void;
  setSearchQuery: (q: string) => void;
  setAutoScroll: (v: boolean) => void;
  clearUnreadAlerts: () => void;
  clearEvents: () => void;
}

export const useEventStore = create<EventStoreState>((set) => ({
  events: [],
  lastSequenceNumber: 0,
  categoryFilter: "ALL",
  searchQuery: "",
  autoScroll: true,
  unreadAlerts: 0,
  appendEvents: (incoming) =>
    set((s) => {
      if (!incoming.length) return s;
      const seen = new Set(s.events.map((e) => e.event_id));
      const added: PublicSimulationEvent[] = [];
      let maxSeq = s.lastSequenceNumber;
      let alertInc = 0;

      for (const ev of incoming) {
        if (seen.has(ev.event_id)) continue;
        seen.add(ev.event_id);
        added.push(ev);
        if (ev.sequence_number > maxSeq) maxSeq = ev.sequence_number;
        if (["PROTECTION", "FAULT", "ERROR"].includes(ev.category.toUpperCase())) {
          alertInc += 1;
        }
      }
      if (!added.length) return s;
      const merged = [...s.events, ...added].slice(-MAX_EVENTS);
      return {
        events: merged,
        lastSequenceNumber: maxSeq,
        unreadAlerts: s.unreadAlerts + alertInc,
      };
    }),
  setCategoryFilter: (categoryFilter) => set({ categoryFilter }),
  setSearchQuery: (searchQuery) => set({ searchQuery }),
  setAutoScroll: (autoScroll) => set({ autoScroll }),
  clearUnreadAlerts: () => set({ unreadAlerts: 0 }),
  clearEvents: () => set({ events: [], unreadAlerts: 0 }),
}));
