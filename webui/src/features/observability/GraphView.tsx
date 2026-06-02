import { useCallback } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useGraph } from "./hooks/useGraph";
import { nodeTypes } from "./graph/nodeTypes";
import { Loader2 } from "lucide-react";
import type { GraphNode, GraphEdge } from "@/lib/types";

interface Props {
  traceId: string | null;
}

export default function GraphView({ traceId }: Props) {
  const { graph, loading, error } = useGraph(traceId);

  const nodes = (graph?.nodes ?? []).map((n: GraphNode) => ({
    id: n.id,
    type: n.type,
    data: n.data as unknown as Record<string, unknown>,
    position: n.position,
  }));

  const edges = (graph?.edges ?? []).map((e: GraphEdge) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    type: "smoothstep",
  }));

  const onInit = useCallback((instance: { fitView: (opts?: { padding?: number }) => void }) => {
    setTimeout(() => instance.fitView({ padding: 0.2 }), 50);
  }, []);

  if (!traceId) {
    return (
      <div className="flex items-center justify-center h-full text-xs text-muted-foreground">
        Select a trace to view its graph.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-xs text-muted-foreground p-4">
        <Loader2 className="h-3 w-3 animate-spin" />
        Loading graph...
      </div>
    );
  }

  if (error) {
    return <div className="text-xs text-red-500 p-4">Failed to load graph.</div>;
  }

  if (!graph || graph.nodes.length === 0) {
    return (
      <div className="flex items-center justify-center h-full text-xs text-muted-foreground">
        No spans found.
      </div>
    );
  }

  return (
    <div className="h-full w-full">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onInit={onInit}
        fitView
        attributionPosition="bottom-left"
        nodesDraggable={false}
      >
        <Background />
        <Controls />
        <MiniMap
          nodeColor={(node) => {
            const colors: Record<string, string> = {
              root: "#10b981",
              iteration: "#3b82f6",
              llm: "#8b5cf6",
              tool: "#f97316",
              dream: "#ec4899",
              memory: "#14b8a6",
            };
            return colors[node.type ?? "other"] ?? "#6b7280";
          }}
        />
      </ReactFlow>
    </div>
  );
}
