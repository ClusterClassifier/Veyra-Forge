import React from "react";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";
import { useEvents } from "@/hooks/useEvents";
import { PageContainer } from "@/layouts/PageContainer";

export default function EventsPage() {
  const { events, categoryFilter, searchQuery, setCategoryFilter, setSearchQuery, clearEvents } = useEvents();

  return (
    <PageContainer
      title="Live Event Stream"
      subtitle="Real-time WebSocket feed from EventBroadcaster"
      actions={<Button size="sm" onClick={clearEvents}>Clear Buffer</Button>}
    >
      <Card>
        <CardHeader className="flex-wrap gap-2">
          <CardTitle>Events ({events.length})</CardTitle>
          <div className="flex items-center gap-2">
            <Select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} className="w-40 text-xs">
              <option value="ALL">All Categories</option>
              <option value="CLOCK_CONTROL">CLOCK_CONTROL</option>
              <option value="FAULT">FAULT</option>
              <option value="PROTECTION">PROTECTION</option>
              <option value="COMMAND">COMMAND</option>
              <option value="INFRASTRUCTURE_CHANGE">INFRASTRUCTURE_CHANGE</option>
              <option value="PERSISTENCE">PERSISTENCE</option>
            </Select>
            <Input
              placeholder="Search payload/target..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-56 text-xs"
            />
          </div>
        </CardHeader>
        <CardContent className="max-h-[540px] space-y-1.5 overflow-y-auto font-mono text-xs">
          {events.length === 0 ? (
            <div className="py-8 text-center text-slate-500">No events matching filter.</div>
          ) : (
            [...events].reverse().map((ev) => (
              <div key={ev.event_id} className="rounded border border-slate-800/80 bg-slate-950/70 p-2">
                <div className="flex items-center justify-between">
                  <span className="text-cyan-300">
                    #{ev.sequence_number} [{ev.category}] {ev.event_type}
                  </span>
                  <span className="text-slate-500">tick={ev.tick} {ev.target_id || ""}</span>
                </div>
                <pre className="mt-1 overflow-x-auto text-[11px] text-slate-400">{JSON.stringify(ev.payload)}</pre>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </PageContainer>
  );
}
