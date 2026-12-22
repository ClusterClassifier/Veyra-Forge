import { useMemo } from "react";
import { useEventStore } from "@/stores/eventStore";

export function useEvents() {
  const {
    events,
    categoryFilter,
    searchQuery,
    autoScroll,
    unreadAlerts,
    lastSequenceNumber,
    setCategoryFilter,
    setSearchQuery,
    setAutoScroll,
    clearUnreadAlerts,
    clearEvents,
  } = useEventStore();

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return events.filter((e) => {
      if (categoryFilter !== "ALL" && e.category.toUpperCase() !== categoryFilter.toUpperCase()) {
        return false;
      }
      if (q) {
        const hay = `${e.event_type} ${e.target_id || ""} ${e.category} ${JSON.stringify(e.payload)}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [events, categoryFilter, searchQuery]);

  return {
    events: filtered,
    totalCount: events.length,
    categoryFilter,
    searchQuery,
    autoScroll,
    unreadAlerts,
    lastSequenceNumber,
    setCategoryFilter,
    setSearchQuery,
    setAutoScroll,
    clearUnreadAlerts,
    clearEvents,
  };
}
