import { Handle, Position, type NodeProps } from "@xyflow/react";
import type { GraphNodeData } from "@/lib/types";

export default function DefaultNode({ data }: NodeProps) {
  const d = data as unknown as GraphNodeData;
  return (
    <div className="bg-background border-2 border-gray-300 rounded-lg px-3 py-2 min-w-[90px] shadow-sm">
      <Handle type="target" position={Position.Top} />
      <div className="text-xs font-semibold text-muted-foreground">{d.label}</div>
      <div className="text-[10px] text-muted-foreground">{d.duration_ms}ms</div>
      <Handle type="source" position={Position.Bottom} />
    </div>
  );
}
