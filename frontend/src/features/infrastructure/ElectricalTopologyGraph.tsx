import React, { useMemo } from "react";
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { InfrastructureSummaryResponse } from "@/types";
import { useInfrastructureStore } from "@/stores/infrastructureStore";

export function ElectricalTopologyGraph({ infra }: { infra: InfrastructureSummaryResponse }) {
  const selectEntity = useInfrastructureStore((s) => s.selectEntity);

  const { nodes, edges } = useMemo(() => {
    const rfNodes: Node[] = infra.nodes.map((n, idx) => ({
      id: n.id,
      position: { x: 80 + (idx % 4) * 230, y: 60 + Math.floor(idx / 4) * 140 },
      data: { label: `${n.id} (${n.node_type})` },
      style: {
        background: n.is_energized ? "#0f2933" : "#0f172a",
        color: "#e2e8f0",
        border: `1px solid ${n.is_energized ? "#06b6d4" : "#334155"}`,
        borderRadius: 8,
        fontSize: 11,
        fontFamily: "monospace",
        padding: 8,
      },
    }));

    const rfEdges: Edge[] = infra.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      animated: e.is_closed,
      label: `${e.resistance_ohm.toFixed(3)}Ω`,
      style: { stroke: e.is_closed ? "#22d3ee" : "#f43f5e", strokeWidth: 2 },
      labelStyle: { fill: "#94a3b8", fontSize: 10 },
    }));

    return { nodes: rfNodes, edges: rfEdges };
  }, [infra.nodes, infra.edges]);

  return (
    <div className="h-[460px] w-full overflow-hidden rounded-lg border border-slate-800 bg-slate-950">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        onNodeClick={(_e, node) => selectEntity(node.id, "NODE")}
        onEdgeClick={(_e, edge) => selectEntity(edge.id, "EDGE")}
      >
        <Background color="#1e293b" gap={18} />
        <Controls />
        <MiniMap nodeColor="#06b6d4" maskColor="rgba(2,6,23,0.75)" />
      </ReactFlow>
    </div>
  );
}
