import { Handle, Position, type NodeProps } from "@xyflow/react";
import type { GraphNodeData } from "@/lib/types";

export default function RootNode({ data }: NodeProps) {
  const d = data as unknown as GraphNodeData;
  const borderColor =
    d.status === "error" ? "border-red-500" : "border-emerald-500";
  return (
    <div
      className={`bg-background border-2 ${borderColor} rounded-lg px-3 py-2 min-w-[100px] shadow-sm`}
    >
      <Handle type="target" position={Position.Top} />
      <div className="text-xs font-semibold text-emerald-700">{d.label}</div>
      <div className="text-[10px] text-muted-foreground">{d.duration_ms}ms</div>
      <Handle type="source" position={Position.Bottom} />
    </div>
  );
}
