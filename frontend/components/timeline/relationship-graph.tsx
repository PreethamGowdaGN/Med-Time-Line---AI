"use client";

import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";
import { EVENT_COLORS, EVENT_LABELS, EVENT_TYPES, formatEventDate } from "@/lib/utils";
import type { Graph } from "@/types";

export const REL_COLORS: Record<string, string> = {
  BEFORE: "#346fe6",
  AFTER: "#346fe6",
  DURING: "#9333ea",
  OVERLAPS: "#f59e0b",
  EQUAL: "#16a34a",
  UNKNOWN: "#94a3b8",
};

const COL_W = 230;
const ROW_H = 120;

/**
 * Layout: dated events left→right in chronological order, one row (lane) per category.
 * Events with no known date sit in a separate bottom lane and only connect through
 * explicit text cues — never through assumed dates.
 */
export function RelationshipGraph({ graph, onSelectEdge, onSelectNode }: {
  graph: Graph;
  onSelectEdge: (id: number) => void;
  onSelectNode: (id: number) => void;
}) {
  const { nodes, edges } = useMemo(() => {
    const dated = graph.nodes.filter((n) => n.event_date).sort((a, b) => a.event_date!.localeCompare(b.event_date!) || a.id - b.id);
    const undated = graph.nodes.filter((n) => !n.event_date);
    const lanes = EVENT_TYPES.filter((t) => dated.some((n) => n.event_type === t));
    const nodes: Node[] = [
      ...dated.map((n, i) => ({ n, x: i * COL_W, y: lanes.indexOf(n.event_type) * ROW_H })),
      ...undated.map((n, i) => ({ n, x: i * COL_W, y: (lanes.length + 0.6) * ROW_H })),
    ].map(({ n, x, y }) => ({
      id: String(n.id),
      position: { x, y },
      data: {
        label: (
          <div className="text-left">
            <p className="text-[10px] font-semibold" style={{ color: EVENT_COLORS[n.event_type] }}>{EVENT_LABELS[n.event_type]}</p>
            <p className="line-clamp-2 text-[11px] font-medium leading-tight text-ink">{n.title}</p>
            <p className="mt-1 text-[10px] text-muted">{formatEventDate(n.event_date, n.date_precision)}</p>
          </div>
        ),
      },
      style: {
        width: 190,
        borderRadius: 12,
        border: `1.5px solid ${n.event_date ? EVENT_COLORS[n.event_type] : "#cbd5e1"}`,
        borderStyle: n.event_date ? "solid" : "dashed",
        background: n.verification_status === "pending" ? "#ffffff" : "#f8fbff",
        padding: 8,
      },
    }));
    const edges: Edge[] = graph.edges.map((e) => ({
      id: String(e.id),
      source: String(e.source),
      target: String(e.target),
      label: e.relationship_type,
      animated: e.method === "explicit_text",
      style: { stroke: REL_COLORS[e.relationship_type], strokeWidth: 1.5, strokeDasharray: e.method === "explicit_text" ? "5 4" : undefined },
      labelStyle: { fontSize: 10, fontWeight: 600, fill: REL_COLORS[e.relationship_type] },
      labelBgStyle: { fill: "white" },
      markerEnd: { type: MarkerType.ArrowClosed, color: REL_COLORS[e.relationship_type] },
    }));
    return { nodes, edges };
  }, [graph]);

  return (
    <div className="h-[560px] rounded-xl border border-line bg-white" aria-label="Event relationship graph">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        fitViewOptions={{ minZoom: 0.6, maxZoom: 1 }}
        minZoom={0.2}
        nodesConnectable={false}
        onEdgeClick={(_, e) => onSelectEdge(Number(e.id))}
        onNodeClick={(_, n) => onSelectNode(Number(n.id))}
        proOptions={{ hideAttribution: true }}
      >
        <Background gap={24} color="#e3eaf4" />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
